"""Offline (rule-based) supervisor: routes a parsed message to tools and phrases the reply.

Works with no API key. Every number in a reply comes from a tool.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.agent import memory, nlu, triage
from app.agent import responses as R
from app.agent import tools as T
from app.agent.lexicon import QUESTIONS
from app.models import Animal, HealthCase
from app.timeutil import local_date


def _names(ctx: T.ToolCtx) -> str:
    return ", ".join(a.name for a in T.animals(ctx)) or "-"


def _lang(ctx: T.ToolCtx) -> str:
    return ctx.lang


# ------------------------------------------------------------------ triage dialogue
def start_triage(ctx: T.ToolCtx, animal: Animal | None, symptoms: list[str], origin: str = "farmer") -> str:
    state = triage.new_session(animal.id if animal else None, animal.name if animal else None, symptoms, origin)
    ctx.steps.append({"type": "triage_start", "symptoms": state["symptoms"], "animal": state["animal_name"]})
    return _advance(ctx, state)


def continue_triage(ctx: T.ToolCtx, state: dict, text: str) -> str:
    extra = nlu.detect_symptoms(nlu.normalize(text))
    state = triage.apply_answer(state, text, extra)
    ctx.steps.append({"type": "triage_answer", "question": state["asked"][-1] if state["asked"] else None,
                      "answer": state["answers"], "symptoms": state["symptoms"]})
    return _advance(ctx, state)


def _advance(ctx: T.ToolCtx, state: dict) -> str:
    qid = triage.next_question(state)
    if qid:
        state["asked"].append(qid)
        state["last_question"] = qid
        memory.set_state(ctx.db, ctx.farmer.id, "triage", state)
        prefix = f"{state['animal_name']}: " if state.get("animal_name") else ""
        intro = ""
        if len(state["asked"]) == 1 and state.get("origin") != "monitor":
            seen = R.symptom_names(state["symptoms"], ctx.lang)
            intro = (R.t("triage_seen", ctx.lang, symptoms=seen) + " ") if seen else ""
        ctx.actions.append({"type": "yes_no"})
        return intro + R.t("triage_ask", ctx.lang, animal=prefix, question=QUESTIONS[qid]["hi" if ctx.lang == "hi" else "en"])
    memory.clear_state(ctx.db, ctx.farmer.id, "triage")
    return finalize_triage(ctx, state)


def finalize_triage(ctx: T.ToolCtx, state: dict) -> str:
    lang = ctx.lang
    animal_name = state.get("animal_name")
    prev = None
    if state.get("animal_id"):
        prev = ctx.db.scalars(select(HealthCase).where(HealthCase.animal_id == state["animal_id"])
                              .order_by(HealthCase.created_at.desc()).limit(1)).first()
    res = T.assess_health(ctx, state["symptoms"], animal_name, None, finalize=True)
    who = f" — {animal_name}" if animal_name else ""
    who2 = f"{animal_name}: " if animal_name else ""
    head = {"emergency": R.t("triage_emergency", lang, animal=who),
            "vet_24h": R.t("triage_vet_24h", lang, animal=who2),
            "monitor": R.t("triage_monitor", lang, animal=who2)}[res["urgency"]]
    parts = [head]
    seen = R.symptom_names(state["symptoms"], lang)
    if seen:
        parts.append(R.t("triage_seen", lang, symptoms=seen))
    if res["first_steps"]:
        parts.append(R.t("triage_steps", lang) + "\n" + "\n".join(f"• {s}" for s in res["first_steps"][:4]))
    if prev:
        parts.append(R.t("triage_history", lang, animal=animal_name, when=R.fmt_date(local_date(prev.created_at), lang),
                         urgency=R.pick(R.URGENCY, prev.urgency, lang)))
    parts.append(R.t("triage_disclaimer", lang))
    parts.append(R.t("triage_followup", lang, animal=animal_name or R.t("animal_word", lang)))
    if res.get("citation"):
        parts.append(R.t("kb_from", lang, title=res["citation"]["title"]))
    ctx.actions.append({"type": "urgency", "level": res["urgency"], "call": "1962" if res["call_1962"] else None})
    return "\n".join(parts)


def emergency_now(ctx: T.ToolCtx, parsed: nlu.Parsed) -> str:
    animal = parsed.animals[0] if parsed.animals else None
    state = triage.new_session(animal.id if animal else None, animal.name if animal else None, parsed.symptoms)
    memory.clear_state(ctx.db, ctx.farmer.id, "triage")
    return finalize_triage(ctx, state)


# ------------------------------------------------------------------ intent handlers
def handle(ctx: T.ToolCtx, parsed: nlu.Parsed) -> str:
    lang = ctx.lang
    it = parsed.intent
    try:
        return _HANDLERS.get(it, _unknown)(ctx, parsed)
    except T.ToolError as e:
        ctx.steps.append({"type": "tool_error", "error": str(e)})
        return R.t("which_animal", lang, names=_names(ctx)) if "Animal not found" in str(e) else str(e)


def _greeting(ctx, p):
    return R.t("greeting", ctx.lang, name=ctx.farmer.name.split()[0])


def _help(ctx, p):
    return R.t("help", ctx.lang)


def _unknown(ctx, p):
    # Short "Gauri 7" style message: offer to log milk (the farmer confirms or corrects).
    if p.animals:
        recs = [r for r in nlu.extract_milk_records(p.text, T.animals(ctx), ctx.today) if 0.5 <= r["litres"] <= 40]
        if recs:
            for r in recs:
                r["session_inferred"] = r.get("session_inferred", True)
            return _propose(ctx, recs)
    return R.t("unknown", ctx.lang)


def _propose(ctx, records: list[dict]) -> str:
    res = T.propose_records(ctx, records)
    return "\n".join(res["summary"]) + "\n" + R.t("save_q", ctx.lang)


def _log_milk(ctx, p):
    return _propose(ctx, p.records)


def _event_records(ctx, p, rtype: str, **extra) -> list[dict]:
    targets = p.animals or []
    if not targets:
        raise T.ToolError("Animal not found")
    return [{"type": rtype, "animal_id": a.id, "date": (p.event_date or ctx.today).isoformat(), **extra} for a in targets]


def _log_vaccination(ctx, p):
    if not p.vaccines:
        return R.t("vacc_unknown", ctx.lang)
    targets = p.animals
    if p.all_animals and not targets:
        targets = [a for a in T.animals(ctx) if a.status not in ("calf",)]
    if not targets:
        return R.t("which_animal", ctx.lang, names=_names(ctx))
    recs = [{"type": "vaccination", "animal_id": a.id, "vaccine_code": code, "date": (p.event_date or ctx.today).isoformat()}
            for a in targets for code in p.vaccines]
    return _propose(ctx, recs)


def _log_insemination(ctx, p):
    return _propose(ctx, _event_records(ctx, p, "insemination", method=p.entities.get("method", "AI")))


def _log_calving(ctx, p):
    return _propose(ctx, _event_records(ctx, p, "calving"))


def _log_heat(ctx, p):
    return _propose(ctx, _event_records(ctx, p, "heat", session=p.entities.get("session", "morning")))


def _log_pregnancy(ctx, p):
    return _propose(ctx, _event_records(ctx, p, "pregnancy", positive=p.entities.get("positive", True)))


def _log_treatment(ctx, p):
    return _propose(ctx, _event_records(ctx, p, "treatment", condition=p.entities.get("condition") or p.text[:120]))


def _remember(ctx, p):
    note = p.entities.get("note") or p.text
    return _propose(ctx, _event_records(ctx, p, "note", note=note))


def _health(ctx, p):
    animal = p.animals[0] if p.animals else None
    if animal is None and len(T.animals(ctx)) == 1:
        animal = T.animals(ctx)[0]
    return start_triage(ctx, animal, p.symptoms)


def _medicine(ctx, p):
    reply = R.t("medicine_refusal", ctx.lang)
    if p.symptoms:
        animal = p.animals[0] if p.animals else None
        return reply + "\n\n" + start_triage(ctx, animal, p.symptoms)
    return reply


def _breeding(ctx, p):
    lang = ctx.lang
    if p.animals:
        lines = []
        for a in p.animals:
            st = T.breeding_status(ctx, a.name)["animal"]
            lines.append(_breeding_line(st, lang, ctx.today))
        return "\n".join(lines)
    res = T.breeding_status(ctx, None, 30)
    if not res["calendar"]:
        return R.t("breed_none", lang, days=30)
    lines = [R.t("breed_calendar_head", lang, days=30)]
    for ev in res["calendar"][:10]:
        lines.append(f"• {R.fmt_date(ev['date'], lang, ctx.today)} — {ev['animal_name']}: {R.pick(R.BREED_EVENT, ev['kind'], lang)}")
    return "\n".join(lines)


def _breeding_line(st: dict, lang: str, today: date) -> str:
    f = lambda d: R.fmt_date(d, lang, today) if d else "-"  # noqa: E731
    name = st["animal_name"]
    if st["state"] == "pregnant":
        line = R.t("breed_pregnant", lang, animal=name, days=st["days_pregnant"], calving=f(st["expected_calving_date"]), dry=f(st["dry_off_date"]))
    elif st["state"] == "inseminated":
        key = "breed_inseminated" if st.get("next_heat_date") else "breed_inseminated_noheat"
        line = R.t(key, lang, animal=name, ai=f(st["last_ai_date"]), check=f(st["pregnancy_check_date"]), heat=f(st.get("next_heat_date")))
    elif st.get("next_heat_date"):
        w = st.get("heat_window") or [st["next_heat_date"], st["next_heat_date"]]
        line = R.t("breed_open", lang, animal=name, heat=f(st["next_heat_date"]), w1=R.fmt_date(w[0], lang), w2=R.fmt_date(w[1], lang))
    else:
        line = R.t("breed_unknown", lang, animal=name)
    if st.get("repeat_breeder"):
        line += R.t("breed_repeat", lang)
    return line


def _vaccines(ctx, p):
    lang = ctx.lang
    res = T.vaccination_plan(ctx, p.animals[0].name if p.animals else None)
    due = res["due"]
    if not due:
        return R.t("vacc_none", lang)
    lines = [R.t("vacc_head", lang)]
    for r in due[:12]:
        when = R.fmt_date(r["due_date"], lang, ctx.today)
        tag = "⏰" if r["status"] == "overdue" else "•"
        lines.append(f"{tag} {r['animal_name']}: {R.vaccine_name(r['code'], lang)} — {when}" + (R.t("overdue", lang) if r["status"] == "overdue" else ""))
    lines.append(R.t("vacc_note", lang))
    return "\n".join(lines)


def _ration(ctx, p):
    lang = ctx.lang
    if not p.animals:
        milking = [a for a in T.animals(ctx) if a.status == "milking"]
        if len(milking) != 1:
            return R.t("which_animal", lang, names=_names(ctx))
        p.animals = milking
    plan = T.ration_for(ctx, p.animals[0].name)
    if not plan["feasible"]:
        return R.t("ration_infeasible", lang)
    inp = plan["inputs"]
    lines = [R.t("ration_head", lang, animal=inp["animal"], weight=int(inp["weight_kg"]), milk=inp["milk_litres"], fat=inp["fat_pct"])]
    for it in plan["items"]:
        lines.append(f"• {R.feed_name(it, lang)}: {it['kg_as_fed']} kg")
    for s in plan["supplements"]:
        lines.append(f"• {R.feed_name(s, lang)}: {s['grams']} g")
    per_l = f" (₹{plan['cost_per_litre']}/L)" if plan.get("cost_per_litre") else ""
    req = plan["requirements"]
    lines.append(R.t("ration_cost", lang, cost=round(plan["daily_cost"]), per_litre=per_l, dm=req["dmi_kg"], cp=req["cp_kg"], tdn=req["tdn_kg"]))
    lines.append(R.t("ration_tip", lang))
    ctx.actions.append({"type": "ration", "plan": plan})
    return "\n".join(lines)


def _earnings(ctx, p):
    lang = ctx.lang
    start, end = p.period or (ctx.today.replace(day=1), ctx.today)
    res = T.earnings_summary(ctx, start.isoformat(), end.isoformat())
    tot = res["totals"]
    lines = [R.t("earn_head", lang, start=R.fmt_date(start, lang), end=R.fmt_date(end, lang), litres=tot["litres"],
                 income=int(tot["income"]), feed=int(tot["feed_cost"]), profit=int(tot["profit"]))]
    rows = [r for r in res["animals"] if r["litres"] > 0]
    if rows:
        best = ", ".join(f"{r['animal_name']} (₹{int(r['profit'])})" for r in rows[:2])
        lines.append(R.t("earn_best", lang, best=best))
    loss = [r for r in res["animals"] if r["profit"] < 0 and r["litres"] > 0]  # dry cows/heifers cost feed by design
    if loss:
        lines.append(R.t("earn_loss", lang, loss=", ".join(f"{r['animal_name']} (₹{int(r['profit'])})" for r in loss[:3])))
    return "\n".join(lines)


def _milk_query(ctx, p):
    lang = ctx.lang
    start, end = p.period or (ctx.today - timedelta(days=6), ctx.today)
    res = T.milk_summary(ctx, p.animals[0].name if p.animals else None, start.isoformat(), end.isoformat())
    lines = [R.t("milk_head", lang, start=R.fmt_date(start, lang), end=R.fmt_date(end, lang), total=res["total_litres"])]
    for r in res["animals"][:10]:
        lines.append(R.t("milk_row", lang, animal=r["animal_name"], litres=r["litres"], avg=r["avg_per_day"]))
    return "\n".join(lines)


def _herd(ctx, p):
    lang = ctx.lang
    rows = T.list_animals(ctx)
    lines = [R.t("herd_head", lang, n=len(rows))]
    for r in rows:
        avg = R.t("per_day", lang, avg=f"{r['milk_avg_7d']:.1f}") if r["milk_avg_7d"] else "-"
        lines.append(R.t("herd_row", lang, name=r["name"], breed=r["breed"], species=R.pick(R.SPECIES, r["species"], lang),
                         status=R.pick(R.STATUS, r["status"], lang), avg=avg))
    return "\n".join(lines)


def _animal_info(ctx, p):
    lang = ctx.lang
    a = p.animals[0]
    s = T.get_animal(ctx, a.name)
    st = s["breeding"]
    lines = [R.t("animal_head", lang, name=s["name"], tag=s["tag_id"], breed=s["breed"], species=R.pick(R.SPECIES, s["species"], lang),
                 lact=s["lactation_number"], status=R.pick(R.STATUS, s["status"], lang)),
             R.t("animal_milk", lang, yesterday=s["milk_yesterday"] or "-", avg=s["milk_avg_7d"] or "-"),
             _breeding_line(st, lang, ctx.today)]
    yc = s.get("yield_check") or {}
    if yc.get("flagged"):
        lines.append(R.t("animal_drop", lang, pct=int(yc["drop_pct"] * 100), base=f"{yc['baseline']:.1f}"))
    if s["open_health_cases"]:
        c = s["open_health_cases"][0]
        lines.append(R.t("animal_case", lang, urgency=R.pick(R.URGENCY, c["urgency"], lang)))
    if s.get("notes"):
        lines.append("📝 " + s["notes"].splitlines()[-1])
    return "\n".join(lines)


def _weather(ctx, p):
    lang = ctx.lang
    fc = T.weather_check(ctx)
    lines = [R.t("weather_head", lang, provider=fc["provider"])]
    for d in fc["days"]:
        lines.append("• " + R.t("weather_day", lang, date=R.fmt_date(d["date"], lang, ctx.today), tmax=d["temp_max_c"], rh=d["humidity_pct"],
                                thi=d["thi"], stress=R.pick(R.STRESS, d["stress"], lang)))
    hs = fc["heat_stress"]
    lines.append(R.t("heat_alert", lang, level=R.pick(R.STRESS, hs["level"], lang)) if hs["level"] != "none" else R.t("no_heat_alert", lang))
    if fc.get("is_mock"):
        lines.append(R.t("mock_note", lang))
    return "\n".join(lines)


def _kb(ctx, p, category: str | None):
    lang = ctx.lang
    text, cite, steps = T.kb_summary(ctx, p.text, category)
    if not text:
        return R.t("kb_none", lang)
    out = [text]
    if steps and category == "vet":
        out.append(R.t("triage_steps", lang) + "\n" + "\n".join(f"• {s}" for s in steps[:3]))
    if cite:
        out.append(R.t("kb_from", lang, title=cite["title"]))
    return "\n".join(out)


def _scheme(ctx, p):
    return _kb(ctx, p, "schemes")


def _vet_kb(ctx, p):
    return _kb(ctx, p, "vet")


def _fallback(ctx, p):
    text, cite, _steps = T.kb_summary(ctx, p.text, None, min_overlap=2)
    if not text:
        return R.t("unknown", ctx.lang)
    return text + "\n" + R.t("kb_from", ctx.lang, title=cite["title"])


_HANDLERS = {
    "greeting": _greeting, "help": _help, "unknown": _unknown, "knowledge_fallback": _fallback,
    "log_milk": _log_milk, "log_vaccination": _log_vaccination, "log_insemination": _log_insemination,
    "log_calving": _log_calving, "log_heat": _log_heat, "log_pregnancy": _log_pregnancy, "log_treatment": _log_treatment,
    "remember_note": _remember, "health_symptom": _health, "medicine_request": _medicine, "breeding_query": _breeding,
    "vaccine_query": _vaccines, "ration_query": _ration, "earnings_query": _earnings, "milk_query": _milk_query,
    "herd_overview": _herd, "animal_info": _animal_info, "weather_query": _weather, "scheme_query": _scheme,
    "vet_knowledge_query": _vet_kb,
}
