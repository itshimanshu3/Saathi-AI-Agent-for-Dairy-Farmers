"""The agent's tools: one implementation shared by the offline brain and the Groq brain.

Eight tool families from the architecture diagram: herd records, vet knowledge, breeding
calc, vaccine planner, ration calc, yield monitor (+ earnings), weather, image model.
Record-changing tools never write directly: they create a *pending confirmation* that the
farmer must approve (human-in-the-loop), see ``propose_records`` / ``apply_records``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import memory, triage
from app.agent import responses as R
from app.agent.lexicon import SYMPTOMS
from app.models import Animal, Farmer, HealthCase, RationPlan, Reminder
from app.rag.retriever import get_retriever
from app.services import breeding, earnings, herd, ration, reminders, text_to_sql, vaccines, weather, yield_monitor
from app.timeutil import local_date

RECORD_TYPES = ("milk", "vaccination", "insemination", "calving", "heat", "pregnancy", "treatment", "note")

# Knowledge-file sections used for short answers, per reply language.
SUMMARY_SECTION = {"en": "Summary", "hi": "Hindi summary"}
STEPS_SECTION = {"en": "Safe first steps", "hi": "Hindi first steps"}


@dataclass
class ToolCtx:
    db: Session
    farmer: Farmer
    today: date
    lang: str = "en"  # reply language: "en" (English) or "hi" (Hindi)
    channel: str = "web"
    steps: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)

    def log(self, tool: str, args: dict, result: Any) -> None:
        summary = result if isinstance(result, (str, int, float)) else json.dumps(result, default=str)[:600]
        self.steps.append({"type": "tool", "tool": tool, "args": args, "result": summary})


class ToolError(ValueError):
    pass


# ------------------------------------------------------------------ helpers
def animals(ctx: ToolCtx) -> list[Animal]:
    return herd.herd(ctx.db, ctx.farmer.id)


def resolve_animal(ctx: ToolCtx, name_or_id: str | int | None) -> Animal | None:
    if name_or_id is None or name_or_id == "":
        return None
    herd_list = animals(ctx)
    if isinstance(name_or_id, int) or (isinstance(name_or_id, str) and name_or_id.isdigit() and len(name_or_id) < 6):
        return next((a for a in herd_list if a.id == int(name_or_id)), None)
    hits = herd.match_animals(herd_list, str(name_or_id), threshold=80)
    return hits[0][0] if hits else None


def _require_animal(ctx: ToolCtx, name: str | int | None) -> Animal:
    a = resolve_animal(ctx, name)
    if a is None:
        raise ToolError(f"Animal not found: {name!r}. Known animals: {', '.join(x.name for x in animals(ctx))}")
    return a


def _d(v: str | date | None, default: date) -> date:
    if v is None or v == "":
        return default
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(v)
    except ValueError as e:
        raise ToolError(f"Invalid date {v!r}; use YYYY-MM-DD") from e


# ------------------------------------------------------------------ 1. herd records
def list_animals(ctx: ToolCtx) -> list[dict]:
    out = []
    for a in animals(ctx):
        out.append({"id": a.id, "name": a.name, "name_hi": a.name_hi, "tag_id": a.tag_id, "species": a.species,
                    "breed": a.breed, "status": a.status, "lactation_number": a.lactation_number,
                    "milk_avg_7d": herd.avg_yield(ctx.db, a.id, ctx.today - timedelta(days=1), 7)})
    ctx.log("list_animals", {}, f"{len(out)} animals")
    return out


def get_animal(ctx: ToolCtx, name: str) -> dict:
    a = _require_animal(ctx, name)
    res = herd.animal_summary(ctx.db, a, ctx.today)
    cases = ctx.db.scalars(select(HealthCase).where(HealthCase.animal_id == a.id).order_by(HealthCase.created_at.desc()).limit(3)).all()
    res["health_history"] = [{"date": local_date(c.created_at).isoformat(), "urgency": c.urgency, "symptoms": c.symptoms} for c in cases]
    ctx.log("get_animal", {"name": name}, {"animal": a.name})
    return res


def milk_summary(ctx: ToolCtx, animal_name: str | None = None, start: str | None = None, end: str | None = None) -> dict:
    a = resolve_animal(ctx, animal_name) if animal_name else None
    e = _d(end, ctx.today)
    s = _d(start, e - timedelta(days=6))
    if s > e:
        s, e = e, s
    res = herd.milk_summary(ctx.db, ctx.farmer.id, s, e, a.id if a else None)
    ctx.log("milk_summary", {"animal": a.name if a else None, "start": s.isoformat(), "end": e.isoformat()}, {"total": res["total_litres"]})
    return res


def query_sql(ctx: ToolCtx, sql: str) -> dict:
    try:
        res = text_to_sql.run(ctx.db, ctx.farmer.id, sql)
    except text_to_sql.UnsafeQuery as e:
        ctx.log("query_sql", {"sql": sql}, f"rejected: {e}")
        raise ToolError(f"Query rejected: {e}") from e
    ctx.log("query_sql", {"sql": sql}, {"rows": res["row_count"]})
    return res


def _validate_record(ctx: ToolCtx, r: dict) -> dict:
    rtype = r.get("type")
    if rtype not in RECORD_TYPES:
        raise ToolError(f"Unknown record type {rtype!r}")
    a = _require_animal(ctx, r.get("animal_id") or r.get("animal") or r.get("animal_name"))
    out = {"type": rtype, "animal_id": a.id, "animal_name": a.name, "date": _d(r.get("date"), ctx.today).isoformat()}
    if date.fromisoformat(out["date"]) > ctx.today + timedelta(days=1):
        raise ToolError("Records cannot be in the future")
    if rtype == "milk":
        litres = float(r.get("litres", -1))
        if not 0 < litres <= 40:
            raise ToolError("litres must be between 0 and 40")
        session = r.get("session") or "morning"
        if session not in ("morning", "evening"):
            raise ToolError("session must be morning or evening")
        out.update(litres=round(litres, 2), session=session, fat_pct=r.get("fat_pct"), snf_pct=r.get("snf_pct"),
                   session_inferred=bool(r.get("session_inferred")))
    elif rtype == "vaccination":
        code = str(r.get("vaccine_code", "")).upper()
        if not vaccines.item_by_code(code):
            raise ToolError("vaccine_code must be one of FMD, HS, BQ, LSD, BRU, DEWORM")
        out.update(vaccine_code=code, kind="deworming" if code == "DEWORM" else "vaccine")
    elif rtype == "insemination":
        out.update(method=r.get("method") or "AI")
    elif rtype == "heat":
        out.update(session=r.get("session") or "morning")
    elif rtype == "pregnancy":
        out.update(positive=bool(r.get("positive")))
    elif rtype == "treatment":
        cond = str(r.get("condition") or "").strip()
        if not cond:
            raise ToolError("condition is required for a treatment record")
        out.update(condition=cond[:120], treated_by=r.get("treated_by"))
    elif rtype == "note":
        note = str(r.get("note") or "").strip()
        if not note:
            raise ToolError("note text is required")
        out.update(note=note[:300])
    return out


def describe_record(r: dict, lang: str, today: date) -> str:
    day = R.fmt_date(r["date"], lang, today)
    if r["type"] == "milk":
        extra = ""
        if r.get("fat_pct"):
            extra += f", fat {r['fat_pct']}%"
        if r.get("snf_pct"):
            extra += f", SNF {r['snf_pct']}%"
        line = R.t("milk_line", lang, animal=r["animal_name"], day=day, session=R.pick(R.SESSION, r["session"], lang),
                   litres=r["litres"], extra=extra)
        return line + (R.t("session_guess", lang) if r.get("session_inferred") else "")
    if r["type"] == "vaccination":
        return R.t("vacc_line", lang, animal=r["animal_name"], vaccine=R.vaccine_name(r["vaccine_code"], lang), date=day)
    if r["type"] == "insemination":
        d = date.fromisoformat(r["date"])
        return R.t("ai_line", lang, animal=r["animal_name"], date=day,
                   check=R.fmt_date(breeding.pregnancy_check_date(d), lang),
                   calving=R.fmt_date(breeding.expected_calving(d, r.get("species", "cow")), lang))
    if r["type"] == "calving":
        return R.t("calving_line", lang, animal=r["animal_name"], date=day, lact=r.get("next_lactation", "?"))
    if r["type"] == "heat":
        when = R.t("ai_evening", lang) if breeding.ai_timing_advice(r["session"]) == "evening_same_day" else R.t("ai_morning", lang)
        return R.t("heat_line", lang, animal=r["animal_name"], date=day, when=when)
    if r["type"] == "pregnancy":
        return R.t("preg_result_pos" if r["positive"] else "preg_result_neg", lang, animal=r["animal_name"], date=day)
    if r["type"] == "treatment":
        return R.t("treat_line", lang, animal=r["animal_name"], date=day, cond=r["condition"])
    if r["type"] == "note":
        return R.t("note_saved", lang, animal=r["animal_name"], note=r["note"])
    return str(r)


def propose_records(ctx: ToolCtx, records: list[dict]) -> dict:
    """Validate records and store them as a pending confirmation (nothing is written yet)."""
    if not records:
        raise ToolError("No records to propose")
    clean = []
    for r in records:
        v = _validate_record(ctx, r)
        a = ctx.db.get(Animal, v["animal_id"])
        if a is None or a.farmer_id != ctx.farmer.id:
            raise ToolError("Unknown animal")
        v["species"] = a.species
        if v["type"] == "calving":
            v["next_lactation"] = a.lactation_number + 1
        clean.append(v)
    lines = [describe_record(r, ctx.lang, ctx.today) for r in clean]
    memory.set_state(ctx.db, ctx.farmer.id, "confirm", {"records": clean, "lines": lines, "channel": ctx.channel})
    ctx.actions.append({"type": "confirm", "lines": lines})
    ctx.log("propose_records", {"records": clean}, {"pending": len(clean)})
    return {"status": "pending_confirmation", "summary": lines,
            "instruction": "Ask the farmer to confirm (yes/no). Nothing is saved until they confirm."}


def apply_records(ctx: ToolCtx, records: list[dict], source: str) -> list[str]:
    """Write confirmed records. Called only after the farmer says yes."""
    done = []
    for r in records:
        a = ctx.db.get(Animal, r["animal_id"])
        if a is None or a.farmer_id != ctx.farmer.id:
            continue
        d = date.fromisoformat(r["date"])
        t = r["type"]
        if t == "milk":
            herd.save_milk(ctx.db, a, d, r["session"], r["litres"], r.get("fat_pct"), r.get("snf_pct"), source)
        elif t == "vaccination":
            herd.save_vaccination(ctx.db, a, r["vaccine_code"], d, r.get("kind", "vaccine"), source=source)
            for rem in ctx.db.scalars(select(Reminder).where(Reminder.animal_id == a.id, Reminder.status == "pending",
                                                             Reminder.dedupe_key.like(f"vacc:{a.id}:{r['vaccine_code']}:%"))):
                rem.status = "done"
        elif t == "insemination":
            herd.save_insemination(ctx.db, a, d, r.get("method", "AI"), source=source)
            reminders.add_reminder(ctx.db, ctx.farmer.id, a.id, "pregnancy_check", breeding.pregnancy_check_date(d),
                                   R.t("rem_pregnancy_check", ctx.lang, name=a.name), None,
                                   f"breed:{a.id}:pregnancy_check:{breeding.pregnancy_check_date(d)}",
                                   created_by="agent")
        elif t == "calving":
            herd.save_calving(ctx.db, a, d, source)
        elif t == "heat":
            herd.save_heat(ctx.db, a, d)
            due = d if breeding.ai_timing_advice(r.get("session", "morning")) == "evening_same_day" else d + timedelta(days=1)
            reminders.add_reminder(ctx.db, ctx.farmer.id, a.id, "custom", due, R.t("rem_ai", ctx.lang, name=a.name, date=R.fmt_date(d, ctx.lang)),
                                   None, f"ai:{a.id}:{d.isoformat()}", created_by="agent")
        elif t == "pregnancy":
            herd.save_pregnancy_result(ctx.db, a, r["positive"], d)
        elif t == "treatment":
            herd.save_treatment(ctx.db, a, d, r["condition"], r.get("treated_by"), source=source)
        elif t == "note":
            memory.add_animal_note(ctx.db, a, r["note"], d.isoformat())
        done.append(describe_record(r, ctx.lang, ctx.today))
    ctx.db.flush()
    ctx.log("apply_records", {"count": len(records)}, {"saved": len(done)})
    return done


# ------------------------------------------------------------------ 2. vet knowledge (RAG) + triage
def search_knowledge(ctx: ToolCtx, query: str, category: str | None = None, k: int = 4) -> list[dict]:
    if category not in (None, "vet", "schemes"):
        category = None
    hits = get_retriever().search(query, k=k, category=category)
    out = [h.to_dict() for h in hits]
    for h in out[:3]:
        if h["chunk_id"] not in {c["chunk_id"] for c in ctx.citations}:
            ctx.citations.append({"chunk_id": h["chunk_id"], "title": h["title"], "section": h["section"], "source": h["source"]})
    ctx.log("search_knowledge", {"query": query, "category": category}, [f"{h['title']} / {h['section']}" for h in out])
    return out


def kb_summary(ctx: ToolCtx, query: str, category: str | None, min_overlap: int = 1) -> tuple[str | None, dict | None, list[str]]:
    """Best-matching document's summary in the reply language (and first steps for vet docs).

    ``min_overlap``: how many distinct query words must appear in the top document; the
    free-text fallback uses 2 so that a stray word ("din", "gaay") does not pull in a random topic.
    """
    from app.rag.retriever import STOP, tokenize

    r = get_retriever()
    hits = r.search(query, k=3, category=category)
    q_words = {t for t in tokenize(query) if t not in STOP and not t.isdigit()}
    overlap = len(q_words & set(tokenize(hits[0].chunk.index_text))) if hits else 0
    if not hits or hits[0].score < 1.0 or overlap < min_overlap:
        ctx.log("kb_summary", {"query": query, "category": category}, "no confident match")
        return None, None, []
    top = hits[0].chunk
    lang = R.norm(ctx.lang)
    saar = r.section(top.doc_id, SUMMARY_SECTION[lang])
    steps_sec = r.section(top.doc_id, STEPS_SECTION[lang])
    steps = [ln.lstrip("- ").strip() for ln in (steps_sec.text.splitlines() if steps_sec else []) if ln.strip().startswith("-")]
    cite = {"chunk_id": (saar or top).chunk_id, "title": top.title, "section": (saar or top).section, "source": top.source}
    ctx.citations.append(cite)
    ctx.log("kb_summary", {"query": query, "category": category}, {"doc": top.title, "score": round(hits[0].score, 2)})
    return (saar.text if saar else top.text), cite, steps


def first_aid(ctx: ToolCtx, symptoms: set[str]) -> tuple[list[str], dict | None]:
    q = triage.topic_query(symptoms)
    r = get_retriever()
    hits = r.search(q, k=3, category="vet", purpose="first_aid")
    if not hits:
        return [], None
    doc = hits[0].chunk.doc_id
    sec = r.section(doc, STEPS_SECTION[R.norm(ctx.lang)])
    steps = [ln.lstrip("- ").strip() for ln in (sec.text.splitlines() if sec else []) if ln.strip().startswith("-")]
    cite = {"chunk_id": sec.chunk_id if sec else hits[0].chunk.chunk_id, "title": hits[0].chunk.title,
            "section": sec.section if sec else hits[0].chunk.section, "source": hits[0].chunk.source}
    ctx.citations.append(cite)
    ctx.log("first_aid", {"query": q}, {"doc": hits[0].chunk.title, "steps": len(steps)})
    return steps, cite


def assess_health(ctx: ToolCtx, symptoms: list[str], animal_name: str | None = None, model_urgency: str | None = None,
                  finalize: bool = True) -> dict:
    """Rule-based urgency (+ optional model opinion, which can only raise it), first steps, case + follow-up."""
    sym = {s for s in symptoms if s in SYMPTOMS or s in ("duration_over_1_day", "not_eating_short")}
    res = triage.classify(sym)
    urgency = res.urgency
    if model_urgency in triage.LEVELS:
        urgency = triage.max_level(urgency, model_urgency)
    a = resolve_animal(ctx, animal_name) if animal_name else None
    steps, cite = first_aid(ctx, sym)
    out = {"urgency": urgency, "rule_urgency": res.urgency, "reasons": res.reasons, "first_steps": steps[:5],
           "call_1962": urgency in ("emergency", "vet_24h"), "animal": a.name if a else None, "citation": cite}
    if finalize:
        case = HealthCase(farmer_id=ctx.farmer.id, animal_id=a.id if a else None, symptoms=sorted(sym), urgency=urgency,
                          reasons=res.reasons, advice="\n".join(steps[:5]), escalated_1962=urgency == "emergency")
        ctx.db.add(case)
        ctx.db.flush()
        follow = ctx.today + timedelta(days=1)
        reminders.add_reminder(ctx.db, ctx.farmer.id, a.id if a else None, "follow_up", follow,
                               R.t("rem_follow_up", ctx.lang, name=a.name if a else R.t("animal_word", ctx.lang)), ", ".join(sorted(sym)),
                               f"follow:{case.id}", created_by="agent")
        out["case_id"] = case.id
        out["follow_up_date"] = follow.isoformat()
    ctx.log("assess_health", {"symptoms": sorted(sym), "animal": out["animal"], "model_urgency": model_urgency},
            {"urgency": urgency, "reasons": res.reasons})
    return out


# ------------------------------------------------------------------ 3-4. breeding + vaccines
def breeding_status(ctx: ToolCtx, animal_name: str | None = None, days: int = 30) -> dict:
    if animal_name:
        a = _require_animal(ctx, animal_name)
        st = breeding.status_for_animal(ctx.db, a, ctx.today).to_dict()
        ctx.log("breeding_status", {"animal": a.name}, {"state": st["state"]})
        return {"animal": st}
    cal = breeding.herd_calendar(ctx.db, ctx.farmer.id, ctx.today, days)
    ctx.log("breeding_calendar", {"days": days}, f"{len(cal)} events")
    return {"calendar": cal, "days": days}


def vaccination_plan(ctx: ToolCtx, animal_name: str | None = None) -> dict:
    rows = vaccines.plan_for_herd(ctx.db, ctx.farmer.id, ctx.today)
    if animal_name:
        a = _require_animal(ctx, animal_name)
        rows = [r for r in rows if r["animal_id"] == a.id]
    due = [r for r in rows if r["status"] in ("overdue", "due_soon")]
    ctx.log("vaccination_plan", {"animal": animal_name}, f"{len(due)} due")
    return {"due": due, "upcoming": [r for r in rows if r["status"] == "upcoming"][:10],
            "schedule_status": vaccines.load_schedule()["status"]}


# ------------------------------------------------------------------ 5. ration
def ration_for(ctx: ToolCtx, animal_name: str | None = None, weight_kg: float | None = None, milk_litres: float | None = None,
               fat_pct: float | None = None, months_pregnant: float | None = None, save: bool = False) -> dict:
    a = resolve_animal(ctx, animal_name) if animal_name else None
    species, lact = (a.species, a.lactation_number) if a else ("cow", 2)
    if a and milk_litres is None:
        milk_litres = herd.avg_yield(ctx.db, a.id, ctx.today - timedelta(days=1), 7) or 0.0
    if a and months_pregnant is None:
        st = breeding.status_for_animal(ctx.db, a, ctx.today)
        months_pregnant = round((st.days_pregnant or 0) / 30.4, 1) if st.state == "pregnant" else 0.0
    weight_kg = weight_kg or (a.weight_kg if a else 350.0)
    fat_pct = fat_pct or earnings.DEFAULT_FAT.get(species, 4.0)
    prices, available = earnings.farmer_prices(ctx.db, ctx.farmer.id)
    inp = ration.RationInput(weight_kg=float(weight_kg), milk_litres=float(min(milk_litres or 0, 40)), fat_pct=float(fat_pct),
                             species=species, months_pregnant=float(months_pregnant or 0), lactation_number=lact,
                             available_feeds=available, prices=prices)
    try:
        plan = ration.solve(inp)
    except ValueError as e:
        raise ToolError(str(e)) from e
    plan["inputs"] = {"animal": a.name if a else None, "weight_kg": inp.weight_kg, "milk_litres": round(inp.milk_litres, 1),
                      "fat_pct": inp.fat_pct, "species": species, "months_pregnant": inp.months_pregnant}
    if save and a and plan["feasible"]:
        for old in ctx.db.scalars(select(RationPlan).where(RationPlan.animal_id == a.id, RationPlan.active.is_(True))):
            old.active = False
        ctx.db.add(RationPlan(farmer_id=ctx.farmer.id, animal_id=a.id, inputs=plan["inputs"], plan=plan, daily_cost=plan["daily_cost"]))
        ctx.db.flush()
    ctx.log("ration_plan", plan["inputs"], {"feasible": plan["feasible"], "daily_cost": plan["daily_cost"]})
    return plan


# ------------------------------------------------------------------ 6. yield monitor + earnings
def yield_check(ctx: ToolCtx) -> list[dict]:
    res = yield_monitor.check_herd(ctx.db, ctx.farmer.id, ctx.today)
    ctx.log("yield_check", {}, [f"{r['animal_name']}: {r['reason']}" for r in res])
    return res


def earnings_summary(ctx: ToolCtx, start: str | None = None, end: str | None = None) -> dict:
    e = _d(end, ctx.today)
    s = _d(start, e.replace(day=1))
    res = earnings.summary(ctx.db, ctx.farmer, s, e)
    ctx.log("earnings", {"start": s.isoformat(), "end": e.isoformat()}, res["totals"])
    return res


# ------------------------------------------------------------------ 7. weather
def weather_check(ctx: ToolCtx) -> dict:
    fc = weather.forecast(ctx.farmer.latitude, ctx.farmer.longitude, ctx.today, ctx.farmer.weather_scenario)
    fc["heat_stress"] = weather.heat_stress_assessment(fc)
    ctx.log("weather", {"scenario": ctx.farmer.weather_scenario}, {"provider": fc["provider"], "level": fc["heat_stress"]["level"]})
    return fc


# ------------------------------------------------------------------ tool specs for the LLM brain
def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


RECORD_SCHEMA = _obj({
    "type": {"type": "string", "enum": list(RECORD_TYPES)},
    "animal": {"type": "string", "description": "Animal name or 12-digit tag"},
    "date": {"type": "string", "description": "YYYY-MM-DD; default today"},
    "session": {"type": "string", "enum": ["morning", "evening"]},
    "litres": {"type": "number"},
    "fat_pct": {"type": "number"},
    "snf_pct": {"type": "number"},
    "vaccine_code": {"type": "string", "enum": ["FMD", "HS", "BQ", "LSD", "BRU", "DEWORM"]},
    "method": {"type": "string", "enum": ["AI", "natural"]},
    "positive": {"type": "boolean"},
    "condition": {"type": "string"},
    "treated_by": {"type": "string"},
    "note": {"type": "string"},
}, ["type", "animal"])

TOOL_SPECS: list[dict] = [
    {"name": "list_animals", "description": "Herd records: list the farmer's animals with status and 7-day average milk.",
     "input_schema": _obj({}, [])},
    {"name": "get_animal", "description": "Herd records: full profile of one animal (tag, breed, lactation, milk, breeding status, vaccinations, open health cases, yield check, notes).",
     "input_schema": _obj({"name": {"type": "string"}}, ["name"])},
    {"name": "milk_summary", "description": "Herd records: milk totals per animal for a date range (default last 7 days).",
     "input_schema": _obj({"animal_name": {"type": "string"}, "start": {"type": "string"}, "end": {"type": "string"}}, [])},
    {"name": "query_sql", "description": "Herd records: run ONE read-only SQLite SELECT over the farmer's data for questions the other tools cannot answer.\n" + text_to_sql.SCHEMA_DOC,
     "input_schema": _obj({"sql": {"type": "string"}}, ["sql"])},
    {"name": "propose_records", "description": "Herd records: propose new records (milk, vaccination, insemination, calving, heat, pregnancy result, treatment by a vet, note). Records are NOT saved: the farmer must confirm. After calling, show the summary and ask the farmer whether to save it.",
     "input_schema": _obj({"records": {"type": "array", "items": RECORD_SCHEMA}}, ["records"])},
    {"name": "search_knowledge", "description": "Vet knowledge / government schemes RAG: search the guideline library. category 'vet' for animal health, 'schemes' for schemes, subsidies, loans, insurance.",
     "input_schema": _obj({"query": {"type": "string"}, "category": {"type": "string", "enum": ["vet", "schemes"]}}, ["query"])},
    {"name": "assess_health", "description": "Triage: classify urgency (emergency / vet_24h / monitor) from symptom codes with the rule engine, get safe first steps from the guidelines, and (finalize=true) open a health case with a follow-up reminder for tomorrow. Ask follow-up questions BEFORE finalizing. The final urgency is never lower than the rule engine's.",
     "input_schema": _obj({
         "symptoms": {"type": "array", "items": {"type": "string", "enum": [*sorted(SYMPTOMS), "duration_over_1_day"]}},
         "animal_name": {"type": "string"},
         "model_urgency": {"type": "string", "enum": ["emergency", "vet_24h", "monitor"]},
         "finalize": {"type": "boolean"}}, ["symptoms"])},
    {"name": "breeding_status", "description": "Breeding calc: for one animal its next heat, pregnancy check, expected calving and dry-off dates; without animal, the herd calendar for the next `days`.",
     "input_schema": _obj({"animal_name": {"type": "string"}, "days": {"type": "integer"}}, [])},
    {"name": "vaccination_plan", "description": "Vaccine planner: overdue and due-soon vaccinations/dewormings from the state schedule.",
     "input_schema": _obj({"animal_name": {"type": "string"}}, [])},
    {"name": "ration_plan", "description": "Ration calc: least-cost balanced daily ration for an animal (uses its weight and recent milk) or for given values. Explain the result in simple words in the farmer's reply language.",
     "input_schema": _obj({"animal_name": {"type": "string"}, "weight_kg": {"type": "number"}, "milk_litres": {"type": "number"},
                           "fat_pct": {"type": "number"}, "months_pregnant": {"type": "number"}, "save": {"type": "boolean"}}, [])},
    {"name": "yield_check", "description": "Yield monitor: compare each milking animal's last 2 days with her own 14-day normal and flag sharp drops.",
     "input_schema": _obj({}, [])},
    {"name": "earnings_summary", "description": "Milk and earnings tracker: income (fat/SNF pricing), feed cost and profit per animal for a date range (default this month).",
     "input_schema": _obj({"start": {"type": "string"}, "end": {"type": "string"}}, [])},
    {"name": "weather_check", "description": "Weather: 3-day forecast with temperature-humidity index (THI) and heat-stress level for the farm.",
     "input_schema": _obj({}, [])},
]

DISPATCH = {
    "list_animals": lambda ctx, a: list_animals(ctx),
    "get_animal": lambda ctx, a: get_animal(ctx, a["name"]),
    "milk_summary": lambda ctx, a: milk_summary(ctx, a.get("animal_name"), a.get("start"), a.get("end")),
    "query_sql": lambda ctx, a: query_sql(ctx, a["sql"]),
    "propose_records": lambda ctx, a: propose_records(ctx, a["records"]),
    "search_knowledge": lambda ctx, a: search_knowledge(ctx, a["query"], a.get("category")),
    "assess_health": lambda ctx, a: assess_health(ctx, a.get("symptoms", []), a.get("animal_name"), a.get("model_urgency"),
                                                  bool(a.get("finalize", True))),
    "breeding_status": lambda ctx, a: breeding_status(ctx, a.get("animal_name"), int(a.get("days") or 30)),
    "vaccination_plan": lambda ctx, a: vaccination_plan(ctx, a.get("animal_name")),
    "ration_plan": lambda ctx, a: ration_for(ctx, a.get("animal_name"), a.get("weight_kg"), a.get("milk_litres"), a.get("fat_pct"),
                                             a.get("months_pregnant"), bool(a.get("save", False))),
    "yield_check": lambda ctx, a: yield_check(ctx),
    "earnings_summary": lambda ctx, a: earnings_summary(ctx, a.get("start"), a.get("end")),
    "weather_check": lambda ctx, a: weather_check(ctx),
}


def run_tool(ctx: ToolCtx, name: str, args: dict) -> tuple[str, bool]:
    """Execute a tool by name for the LLM loop. Returns (json_result, is_error)."""
    fn = DISPATCH.get(name)
    if fn is None:
        return json.dumps({"error": f"unknown tool {name}"}), True
    if not isinstance(args, dict):
        return json.dumps({"error": "tool input must be an object"}), True
    try:
        return json.dumps(fn(ctx, args), default=str, ensure_ascii=False)[:12000], False
    except ToolError as e:
        ctx.steps.append({"type": "tool_error", "tool": name, "args": args, "error": str(e)})
        return json.dumps({"error": str(e)}, ensure_ascii=False), True
    except (KeyError, TypeError, ValueError) as e:
        ctx.steps.append({"type": "tool_error", "tool": name, "args": args, "error": repr(e)})
        return json.dumps({"error": f"invalid input: {e}"}), True
