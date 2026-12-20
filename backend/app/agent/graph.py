"""One farmer turn as a LangGraph state machine.

    load_context -> input_guard -> route --+--> confirm ----------+
                                           +--> triage_followup --+
                                           +--> emergency --------+--> output_guard -> persist -> END
                                           +--> medicine ---------+
                                           +--> supervisor -------+   (Groq or offline brain)

Deterministic nodes (confirm, triage follow-up, emergency, medicine refusal) behave the same in
both modes, so the safety-critical paths never depend on the model.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agent import groq_brain, memory, nlu, offline_brain, safety, triage
from app.agent import responses as R
from app.agent import tools as T
from app.agent.lexicon import yes_no
from app.config import get_settings
from app.models import AgentRun, ConversationState, Farmer
from app.timeutil import now_local, today

log = logging.getLogger(__name__)

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LATIN = re.compile(r"[A-Za-z]")


class TurnState(TypedDict, total=False):
    ctx: T.ToolCtx
    text: str
    mode: str
    trigger: str
    history: list[dict]
    parsed: nlu.Parsed
    pending: ConversationState | None
    input_check: safety.InputCheck
    route: str
    reply: str
    error: str | None
    safety_info: dict
    started: float
    run_id: int
    message_id: int


def detect_language(text: str, default: str = "en") -> str:
    """Reply language: the farmer's chosen language (English or Hindi); a message typed in Devanagari gets Hindi."""
    dev, lat = len(DEVANAGARI.findall(text)), len(LATIN.findall(text))
    if dev > lat:
        return "hi"
    return R.norm(default)


# ------------------------------------------------------------------ nodes
def load_context(s: TurnState) -> TurnState:
    ctx = s["ctx"]
    history = [{"role": m.role, "content": m.content} for m in memory.recent_messages(ctx.db, ctx.farmer.id, 10)]
    parsed = nlu.parse(s["text"], T.animals(ctx), ctx.today, now_local().hour)
    pending = memory.latest_state(ctx.db, ctx.farmer.id)
    ctx.steps.append({"type": "nlu", **parsed.summary()})
    if pending:
        ctx.steps.append({"type": "pending_state", "kind": pending.kind})
    return {"history": history, "parsed": parsed, "pending": pending}


def input_guard(s: TurnState) -> TurnState:
    chk = safety.check_input(s["text"])
    s["ctx"].steps.append({"type": "input_guard", **chk.to_dict()})
    return {"input_check": chk}


def _short(text: str) -> bool:
    return len(text.split()) <= 5


def route(s: TurnState) -> TurnState:
    ctx, p, pending, chk = s["ctx"], s["parsed"], s.get("pending"), s["input_check"]
    yn = yes_no(s["text"])
    r = "supervisor"
    new_task = p.intent not in ("unknown", "knowledge_fallback", "greeting", "help", "health_symptom")
    # A reply to "Save karun?" is a bare yes/no. "Bhuri chara nahi kha rahi" contains "nahi" but is a new
    # complaint (it has symptoms), and "nahi, 7 litre tha" is a correction (it has records): neither answers.
    answers_confirm = yn is not None and not p.symptoms and not p.records and (_short(s["text"]) or not new_task)
    # any real request other than a yes/no means the farmer moved on from the pending confirmation
    moved_on = p.intent not in ("unknown", "knowledge_fallback", "greeting", "help")
    if chk.emergency:
        r = "emergency"
    elif pending is not None and pending.kind == "confirm" and answers_confirm:
        r = "confirm"
    elif pending is not None and pending.kind == "triage" and (yn is not None or p.intent in ("health_symptom", "unknown", "knowledge_fallback")) \
            and not (new_task and yn is None):
        r = "triage_followup"
    elif chk.medicine_request or p.intent == "medicine_request":
        r = "medicine"
    if pending is not None and r != "confirm" and pending.kind == "confirm" and (moved_on or r != "supervisor"):
        memory.clear_state(ctx.db, ctx.farmer.id, "confirm")  # farmer moved on without answering
        ctx.steps.append({"type": "pending_dropped", "kind": "confirm"})
    if pending is not None and r == "supervisor" and pending.kind == "triage" and new_task:
        memory.clear_state(ctx.db, ctx.farmer.id, "triage")  # farmer changed topic; a later "haan" must not be misread
        ctx.steps.append({"type": "pending_dropped", "kind": "triage"})
    ctx.steps.append({"type": "route", "route": r})
    return {"route": r}


def confirm_node(s: TurnState) -> TurnState:
    ctx, pending = s["ctx"], s["pending"]
    assert pending is not None  # routed here only when a confirmation is pending
    payload = pending.payload
    memory.clear_state(ctx.db, ctx.farmer.id, "confirm")
    if yes_no(s["text"]) == "yes":
        done = T.apply_records(ctx, payload["records"], source=ctx.channel)
        ctx.actions.append({"type": "saved", "count": len(done)})
        what = "\n".join(done) if len(done) > 1 else (done[0] if done else "-")
        return {"reply": R.t("saved", ctx.lang, what=("\n" + what) if len(done) > 1 else what)}
    ctx.actions.append({"type": "cancelled"})
    return {"reply": R.t("cancelled", ctx.lang)}


def triage_node(s: TurnState) -> TurnState:
    ctx, pending = s["ctx"], s["pending"]
    assert pending is not None  # routed here only when a triage session is pending
    return {"reply": offline_brain.continue_triage(ctx, dict(pending.payload), s["text"])}


def emergency_node(s: TurnState) -> TurnState:
    ctx, p = s["ctx"], s["parsed"]
    if not p.symptoms:
        p.symptoms = s["input_check"].symptoms
    pending = s.get("pending")
    if not p.animals and pending is not None and pending.kind == "triage":
        st = pending.payload
        a = T.resolve_animal(ctx, st.get("animal_id"))
        if a:
            p.animals = [a]
    return {"reply": offline_brain.emergency_now(ctx, p)}


def medicine_node(s: TurnState) -> TurnState:
    return {"reply": offline_brain.handle(s["ctx"], _as_medicine(s["parsed"]))}


def _as_medicine(p: nlu.Parsed) -> nlu.Parsed:
    p.intent = "medicine_request"
    return p


def supervisor_node(s: TurnState) -> TurnState:
    ctx = s["ctx"]
    if s["mode"] == "groq":
        try:
            reply = groq_brain.run(ctx, s["text"], s.get("history"))
            if reply:
                return {"reply": reply}
            ctx.steps.append({"type": "llm_empty"})
        except groq_brain.BrainRefused as e:
            ctx.steps.append({"type": "llm_refusal", "category": str(e)})
        except groq_brain.BrainUnavailable as e:
            ctx.steps.append({"type": "fallback_offline", "reason": str(e)[:300]})
            log.warning("Groq unavailable, using offline brain: %s", e)
        # Start the offline brain from a clean slate (the model may have proposed records before failing).
        memory.clear_state(ctx.db, ctx.farmer.id, "confirm")
        ctx.actions.clear()
        return {"reply": offline_brain.handle(ctx, s["parsed"]), "mode": "offline_fallback"}
    return {"reply": offline_brain.handle(ctx, s["parsed"])}


def output_guard(s: TurnState) -> TurnState:
    ctx = s["ctx"]
    reply = (s.get("reply") or "").strip() or R.t("unknown", ctx.lang)
    out = safety.check_output(reply, ctx.lang)
    reply = out.text
    info: dict[str, Any] = {"redacted": out.redacted, "drug_or_dose_hits": out.hits[:10]}
    # Urgency is decided by code: an emergency must always carry the 1962 instruction.
    urgency = next((a["level"] for a in reversed(ctx.actions) if a.get("type") == "urgency"), None)
    if urgency is None:
        assess = [st for st in ctx.steps if st.get("type") == "tool" and st.get("tool") == "assess_health"]
        if assess and '"urgency": "emergency"' in str(assess[-1].get("result")):
            urgency = "emergency"
    if urgency == "emergency" and "1962" not in reply:
        reply = R.t("triage_emergency", ctx.lang, animal="") + "\n" + reply
        info["forced_1962"] = True
    # Tell the farmer when an unanswered "Save karun?" was dropped, unless a new proposal replaced it.
    dropped = any(st.get("type") == "pending_dropped" and st.get("kind") == "confirm" for st in ctx.steps)
    if dropped and not any(a.get("type") == "confirm" for a in ctx.actions):
        reply = f"{reply}\n\n{R.t('confirm_dropped', ctx.lang)}"
    # A proposal must always end with the confirmation question.
    if any(a.get("type") == "confirm" for a in ctx.actions) and memory.get_state(ctx.db, ctx.farmer.id, "confirm"):
        q = R.t("save_q", ctx.lang)
        if "?" not in reply[-40:]:
            reply = f"{reply}\n{q}"
    info["urgency"] = urgency
    ctx.steps.append({"type": "output_guard", **info})
    return {"reply": reply, "safety_info": info}


def persist(s: TurnState) -> TurnState:
    ctx = s["ctx"]
    meta = {"route": s.get("route"), "intent": s["parsed"].intent if s.get("parsed") else None,
            "mode": s.get("mode"), "actions": ctx.actions, "citations": ctx.citations}
    if s.get("trigger", "user") == "user":
        memory.add_message(ctx.db, ctx.farmer.id, "user", s["text"], ctx.channel)
    msg = memory.add_message(ctx.db, ctx.farmer.id, "assistant", s["reply"], ctx.channel, meta)
    run = AgentRun(farmer_id=ctx.farmer.id, trigger=s.get("trigger", "user"), channel=ctx.channel, mode=s.get("mode", "offline"),
                   input_text=s["text"][:2000], route=s.get("route", ""), intent=meta["intent"], steps=_jsonable(ctx.steps),
                   safety=_jsonable({"input": s["input_check"].to_dict() if s.get("input_check") else {}, "output": s.get("safety_info", {})}),
                   output_text=s["reply"], latency_ms=int((time.perf_counter() - s["started"]) * 1000), error=s.get("error"))
    ctx.db.add(run)
    ctx.db.flush()
    return {"run_id": run.id, "message_id": msg.id}


def _jsonable(v: Any) -> Any:
    import json

    return json.loads(json.dumps(v, default=str))


# ------------------------------------------------------------------ graph
def _pick(s: TurnState) -> str:
    return s["route"]


def build_graph():
    g = StateGraph(TurnState)
    g.add_node("load_context", load_context)
    g.add_node("input_guard", input_guard)
    g.add_node("route", route)
    g.add_node("confirm", confirm_node)
    g.add_node("triage_followup", triage_node)
    g.add_node("emergency", emergency_node)
    g.add_node("medicine", medicine_node)
    g.add_node("supervisor", supervisor_node)
    g.add_node("output_guard", output_guard)
    g.add_node("persist", persist)
    g.add_edge(START, "load_context")
    g.add_edge("load_context", "input_guard")
    g.add_edge("input_guard", "route")
    g.add_conditional_edges("route", _pick, ["confirm", "triage_followup", "emergency", "medicine", "supervisor"])
    for n in ("confirm", "triage_followup", "emergency", "medicine", "supervisor"):
        g.add_edge(n, "output_guard")
    g.add_edge("output_guard", "persist")
    g.add_edge("persist", END)
    return g.compile()


_GRAPH = None


def graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def mermaid() -> str:
    return graph().get_graph().draw_mermaid()


def run_turn(db: Session, farmer: Farmer, text: str, channel: str = "web", mode: str | None = None) -> dict:
    """Process one farmer message end to end. Commits nothing: the caller owns the transaction."""
    text = (text or "").strip()[:1000]
    lang = detect_language(text, farmer.language)
    mode = mode or get_settings().resolved_llm_provider()
    ctx = T.ToolCtx(db=db, farmer=farmer, today=today(), lang=lang, channel=channel)
    state: TurnState = {"ctx": ctx, "text": text, "mode": mode, "trigger": "user", "started": time.perf_counter()}
    try:
        out = graph().invoke(state)
    except Exception as e:  # last-resort guard: never leave the farmer without a reply
        log.exception("agent turn failed")
        db.rollback()
        reply = R.t("unknown", lang)
        run = AgentRun(farmer_id=farmer.id, trigger="user", channel=channel, mode=mode, input_text=text, route="error",
                       steps=_jsonable(ctx.steps), output_text=reply, error=repr(e)[:2000])
        db.add(run)
        db.flush()
        return {"reply": reply, "route": "error", "intent": None, "mode": mode, "lang": lang, "actions": [],
                "citations": [], "steps": ctx.steps, "run_id": run.id, "error": repr(e)}
    return {"reply": out["reply"], "route": out.get("route"), "intent": out["parsed"].intent, "mode": out.get("mode", mode),
            "lang": lang, "actions": ctx.actions, "citations": ctx.citations, "steps": _jsonable(ctx.steps),
            "run_id": out.get("run_id"), "urgency": (out.get("safety_info") or {}).get("urgency"),
            "pending": _pending_kind(db, farmer.id), "at": datetime.now().isoformat(timespec="seconds")}


def _pending_kind(db: Session, farmer_id: int) -> str | None:
    st = memory.latest_state(db, farmer_id)
    return st.kind if st else None


def start_monitor_triage(db: Session, farmer: Farmer, animal_id: int, animal_name: str, symptoms: list[str], question_id: str) -> None:
    """Used by the morning digest: the digest already asked ``question_id``; the reply continues triage."""
    st = triage.new_session(animal_id, animal_name, symptoms, origin="monitor")
    st["asked"].append(question_id)
    st["last_question"] = question_id
    memory.set_state(db, farmer.id, "triage", st)
