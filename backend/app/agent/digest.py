"""Morning digest: a proactive LangGraph run that turns the day's checks into ONE short message.

    refresh_reminders -> yield_monitor -> planner -> weather -> milk -> compose -> deliver

A sharp milk drop opens a monitoring triage: the digest asks "any udder swelling?" and the
farmer's yes/no continues the health dialogue in the normal chat graph.
"""

from __future__ import annotations

import itertools
import logging
import time
from datetime import date, timedelta
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent import memory
from app.agent import responses as R
from app.agent import tools as T
from app.models import AgentRun, Alert, Animal, Farmer, Message, MilkRecord
from app.services import breeding, earnings, reminders

log = logging.getLogger(__name__)
MAX_ITEMS = 3


class DigestState(TypedDict, total=False):
    ctx: T.ToolCtx
    started: float
    drops: list[dict]
    followups: list[dict]
    vaccines: list[dict]
    heats: list[dict]
    breeding: list[dict]
    heat_stress: dict
    milk: dict
    missing: list[str]
    text: str
    sections: list[str]
    delivered: list[str]
    run_id: int


def _add_alert(db: Session, farmer_id: int, animal_id: int | None, kind: str, severity: str, message: str, data: dict, key: str) -> None:
    if db.scalar(select(Alert.id).where(Alert.farmer_id == farmer_id, Alert.dedupe_key == key)):
        return
    try:
        with db.begin_nested():
            db.add(Alert(farmer_id=farmer_id, animal_id=animal_id, kind=kind, severity=severity, message=message, data=data, dedupe_key=key))
    except IntegrityError:
        pass


def _join(items: list[str]) -> str:
    extra = len(items) - MAX_ITEMS
    return ", ".join(items[:MAX_ITEMS]) + (f" +{extra}" if extra > 0 else "")


# ------------------------------------------------------------------ nodes
def refresh_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    created = reminders.refresh(ctx.db, ctx.farmer.id, ctx.today)
    ctx.steps.append({"type": "reminders_refresh", "created": len(created)})
    return {}


def yield_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    drops = [r for r in T.yield_check(ctx) if r["flagged"]]
    drops.sort(key=lambda r: -(r["drop_pct"] or 0))
    for r in drops:
        msg = R.t("alert_yield_drop", ctx.lang, animal=r["animal_name"], pct=int((r["drop_pct"] or 0) * 100),
                  recent=r["recent"], base=r["baseline"])
        _add_alert(ctx.db, ctx.farmer.id, r["animal_id"], "yield_drop", "high" if r["severity"] == "high" else "medium", msg, r,
                   f"drop:{r['animal_id']}:{ctx.today.isoformat()}")
    return {"drops": drops}


def planner_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    animals = {a.id: a for a in T.animals(ctx)}
    due = reminders.pending(ctx.db, ctx.farmer.id, ctx.today, horizon_days=3)
    followups = [reminders.to_dict(r, animals, ctx.lang) for r in due if r.kind == "follow_up" and r.due_date <= ctx.today]
    vacc = [reminders.to_dict(r, animals, ctx.lang) for r in due if r.kind in ("vaccination", "deworming")]
    cal = breeding.herd_calendar(ctx.db, ctx.farmer.id, ctx.today, horizon_days=3)
    heats = [e for e in cal if e["kind"] == "heat" and date.fromisoformat(e["date"]) <= ctx.today + timedelta(days=1)]
    other = [e for e in cal if e["kind"] != "heat"]
    ctx.log("planner", {}, {"followups": len(followups), "vaccines": len(vacc), "heats": len(heats), "breeding": len(other)})
    return {"followups": followups, "vaccines": vacc, "heats": heats, "breeding": other}


def weather_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    try:
        fc = T.weather_check(ctx)
    except Exception as e:  # noqa: BLE001 - weather must never block the digest
        ctx.steps.append({"type": "weather_error", "error": str(e)[:200]})
        return {"heat_stress": {"level": "none"}}
    first = fc["days"][:2]
    worst = max(first, key=lambda d: d["thi"]) if first else None
    hs = {"level": worst["stress"] if worst else "none", "thi": worst["thi"] if worst else None,
          "date": worst["date"] if worst else None, "provider": fc["provider"]}
    if hs["level"] in ("moderate", "severe"):
        _add_alert(ctx.db, ctx.farmer.id, None, "heat_stress", "high" if hs["level"] == "severe" else "medium",
                   R.t("alert_heat_stress", ctx.lang, level=R.pick(R.STRESS, hs["level"], ctx.lang), thi=hs["thi"]), hs,
                   f"heat:{hs['date']}")
    return {"heat_stress": hs}


def milk_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    y = ctx.today - timedelta(days=1)
    summ = earnings.summary(ctx.db, ctx.farmer, y, y)
    milking = [a for a in T.animals(ctx) if a.status == "milking"]
    have = set(ctx.db.scalars(select(MilkRecord.animal_id).where(MilkRecord.date == y,
                                                                   MilkRecord.animal_id.in_([a.id for a in milking]))))
    missing = [a.name for a in milking if a.id not in have]
    if missing and len(missing) < len(milking):
        _add_alert(ctx.db, ctx.farmer.id, None, "missing_records", "low", R.t("alert_missing_records", ctx.lang, names=", ".join(missing)),
                   {"animals": missing, "date": y.isoformat()}, f"missing:{y.isoformat()}")
    return {"milk": summ["totals"], "missing": missing}


def compose_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    lang = ctx.lang
    lines = [R.t("digest_head", lang, name=ctx.farmer.name.split()[0])]
    important = 0
    drops = s.get("drops") or []
    if drops:
        d = drops[0]
        lines.append(R.t("digest_drop", lang, animal=d["animal_name"], days=max(d.get("days_low") or 2, 2),
                         pct=round((d["drop_pct"] or 0) * 100), recent=d["recent"], base=d["baseline"]))
        important += 1
    if s.get("followups"):
        lines.append(R.t("digest_followup", lang, items=_join(sorted({f["animal_name"] or R.t("animal_word", lang) for f in s["followups"]}))))
        important += 1
    if s.get("heat_stress", {}).get("level") in ("moderate", "severe"):
        hs = s["heat_stress"]
        lines.append(R.t("digest_weather", lang, level=R.pick(R.STRESS, hs["level"], lang), thi=hs["thi"]))
        important += 1
    if s.get("vaccines"):
        items = [f"{v['title']} ({R.fmt_date(v['due_date'], lang, ctx.today)})" for v in s["vaccines"]]
        lines.append(R.t("digest_vacc", lang, items=_join(items)))
        important += 1
    if s.get("heats"):
        lines.append(R.t("digest_heat", lang, items=_join([f"{e['animal_name']} ({R.fmt_date(e['date'], lang, ctx.today)})" for e in s["heats"]])))
        important += 1
    if s.get("breeding"):
        items = [f"{e['animal_name']}: {R.pick(R.BREED_EVENT, e['kind'], lang)} {R.fmt_date(e['date'], lang, ctx.today)}" for e in s["breeding"]]
        lines.append(R.t("digest_breeding", lang, items=_join(items)))
        important += 1
    milk = s.get("milk") or {}
    if milk.get("litres"):
        lines.append(R.t("digest_milk", lang, litres=milk["litres"], income=int(milk.get("income") or 0)))
    if s.get("missing"):
        lines.append(R.t("digest_missing", lang, names=_join(s["missing"])))
    if important == 0:
        lines.append(R.t("digest_quiet", lang))
    return {"text": "\n".join(lines), "sections": [ln.split(" ")[0] for ln in lines[1:]]}


def deliver_node(s: DigestState) -> DigestState:
    ctx = s["ctx"]
    delivered = ["web"]
    drops = s.get("drops") or []
    if drops and memory.get_state(ctx.db, ctx.farmer.id, "triage") is None:
        from app.agent.graph import start_monitor_triage

        d = drops[0]
        start_monitor_triage(ctx.db, ctx.farmer, d["animal_id"], d["animal_name"], ["reduced_milk"], "q_udder")
        ctx.steps.append({"type": "triage_opened", "animal": d["animal_name"], "question": "q_udder"})
    memory.add_message(ctx.db, ctx.farmer.id, "assistant", s["text"], "digest", {"kind": "morning_digest", "date": ctx.today.isoformat()})
    if ctx.farmer.telegram_chat_id:
        from app.channels import telegram

        ok, info = telegram.send_message(ctx.farmer.telegram_chat_id, s["text"])
        ctx.steps.append({"type": "telegram_send", "ok": ok, "info": info})
        if ok:
            delivered.append("telegram")
    if ctx.farmer.whatsapp_id:
        from app.channels import whatsapp

        ok, info = whatsapp.deliver_digest(ctx.farmer, s["text"])
        ctx.steps.append({"type": "whatsapp_send", "ok": ok, "info": info})
        if ok:
            delivered.append("whatsapp")
    run = AgentRun(farmer_id=ctx.farmer.id, trigger="scheduler", channel="digest", mode="offline", input_text="morning_digest",
                   route="digest", intent="morning_digest", steps=_jsonable(ctx.steps), safety={}, output_text=s["text"],
                   latency_ms=int((time.perf_counter() - s["started"]) * 1000))
    ctx.db.add(run)
    ctx.db.flush()
    return {"delivered": delivered, "run_id": run.id}


def _jsonable(v: Any) -> Any:
    import json

    return json.loads(json.dumps(v, default=str))


def build_graph():
    g = StateGraph(DigestState)
    order = [("refresh_reminders", refresh_node), ("yield_monitor", yield_node), ("planner", planner_node),
             ("weather", weather_node), ("milk", milk_node), ("compose", compose_node), ("deliver", deliver_node)]
    for name, fn in order:
        g.add_node(name, fn)
    g.add_edge(START, order[0][0])
    for (a, _), (b, _) in itertools.pairwise(order):
        g.add_edge(a, b)
    g.add_edge(order[-1][0], END)
    return g.compile()


_GRAPH = None


def graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def already_sent(db: Session, farmer_id: int, day: date) -> bool:
    last = db.scalars(select(Message).where(Message.farmer_id == farmer_id, Message.channel == "digest")
                      .order_by(Message.id.desc()).limit(1)).first()
    return bool(last and (last.meta or {}).get("date") == day.isoformat())


def run_digest(db: Session, farmer: Farmer, day: date, force: bool = False) -> dict:
    """Build and deliver today's digest for one farmer (idempotent per day unless ``force``)."""
    if not force and already_sent(db, farmer.id, day):
        return {"skipped": True, "reason": "already sent today"}
    ctx = T.ToolCtx(db=db, farmer=farmer, today=day, lang=R.norm(farmer.language), channel="digest")
    out = graph().invoke({"ctx": ctx, "started": time.perf_counter()})
    return {"skipped": False, "text": out["text"], "delivered": out["delivered"], "run_id": out["run_id"],
            "drops": [d["animal_name"] for d in out.get("drops") or []], "steps": _jsonable(ctx.steps)}


def run_all(db_factory, day: date) -> list[dict]:
    """Scheduler entry point: one transaction per farmer so one failure does not stop the rest."""
    results = []
    with db_factory() as db:
        farmer_ids = list(db.scalars(select(Farmer.id)))
    for fid in farmer_ids:
        with db_factory() as db:
            try:
                farmer = db.get(Farmer, fid)
                res = run_digest(db, farmer, day)
                db.commit()
                results.append({"farmer_id": fid, **{k: v for k, v in res.items() if k != "steps"}})
            except Exception as e:  # pragma: no cover - defensive
                db.rollback()
                log.exception("digest failed for farmer %s", fid)
                results.append({"farmer_id": fid, "error": repr(e)})
    return results


__all__ = ["Animal", "already_sent", "graph", "run_all", "run_digest"]
