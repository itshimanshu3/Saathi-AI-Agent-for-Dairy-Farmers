"""Chat with the agent, its execution logs, the morning digest and the system status."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import digest, groq_brain
from app.agent.graph import mermaid, run_turn
from app.api.schemas import ChatIn
from app.channels import whatsapp
from app.config import BACKEND_DIR, get_settings
from app.db import get_db
from app.deps import get_current_farmer
from app.models import AgentRun, Farmer, Message
from app.rag.retriever import get_retriever
from app.services import image_check, stt, weather
from app.timeutil import today

router = APIRouter(prefix="/api", tags=["agent"])
MAX_AUDIO = 10 * 1024 * 1024


def _msg(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "channel": m.channel, "content": m.content, "meta": m.meta or {},
            "created_at": m.created_at.isoformat()}


@router.post("/chat")
def chat(body: ChatIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    res = run_turn(db, farmer, body.text, channel="web")
    db.commit()
    return res


@router.get("/chat/history")
def history(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> list[dict]:
    rows = db.scalars(select(Message).where(Message.farmer_id == farmer.id).order_by(Message.id.desc()).limit(limit)).all()
    return [_msg(m) for m in reversed(rows)]


@router.post("/chat/voice")
async def chat_voice(audio: UploadFile = File(...), db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    data = await audio.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Audio too large (max 10 MB)")
    if not stt.available():
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED,
                            "Server speech-to-text is not enabled (STT_PROVIDER=faster-whisper). Use the mic button in the browser instead.")
    suffix = Path(audio.filename or "a.webm").suffix[:8] or ".webm"
    text = stt.transcribe(data, suffix=suffix)
    if not text:
        raise HTTPException(422, "Could not understand the audio")
    res = run_turn(db, farmer, text, channel="web")
    db.commit()
    return {"transcript": text, **res}


@router.post("/chat/image")
async def chat_image(image: UploadFile = File(...), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    data = await image.read(image_check.MAX_BYTES + 1)
    res = image_check.classify(data)
    if res.get("error"):
        raise HTTPException(422, res["error"])
    return res


@router.get("/agent/runs")
def runs(limit: int = Query(50, ge=1, le=200), route: str | None = Query(None, max_length=30), db: Session = Depends(get_db),
         farmer: Farmer = Depends(get_current_farmer)) -> list[dict]:
    q = select(AgentRun).where(AgentRun.farmer_id == farmer.id)
    if route:
        q = q.where(AgentRun.route == route)
    rows = db.scalars(q.order_by(AgentRun.id.desc()).limit(limit)).all()
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "trigger": r.trigger, "channel": r.channel, "mode": r.mode,
             "route": r.route, "intent": r.intent, "input_text": r.input_text[:200], "output_text": r.output_text[:300],
             "latency_ms": r.latency_ms, "error": bool(r.error), "tool_calls": sum(1 for s in r.steps or [] if s.get("type") == "tool"),
             "redacted": bool((r.safety or {}).get("output", {}).get("redacted"))} for r in rows]


@router.get("/agent/runs/{run_id}")
def run_detail(run_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    r = db.get(AgentRun, run_id)
    if r is None or r.farmer_id != farmer.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return {"id": r.id, "created_at": r.created_at.isoformat(), "trigger": r.trigger, "channel": r.channel, "mode": r.mode,
            "route": r.route, "intent": r.intent, "input_text": r.input_text, "output_text": r.output_text, "steps": r.steps,
            "safety": r.safety, "latency_ms": r.latency_ms, "error": r.error}


@router.get("/agent/graph")
def agent_graph(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    return {"turn": mermaid(), "digest": digest.graph().get_graph().draw_mermaid()}


@router.post("/digest/run")
def run_digest_now(force: bool = True, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    res = digest.run_digest(db, farmer, today(), force=force)
    db.commit()
    return res


@router.get("/system/status")
def system_status(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    s = get_settings()
    r = get_retriever()
    try:
        rag = dict(r.ensure().info)
    except Exception as e:  # noqa: BLE001  # pragma: no cover - status must not fail
        rag = {"error": str(e)}
    from app.scheduler import scheduler_status

    return {"llm": groq_brain.describe(), "rag": rag, "stt": stt.status(), "image_model": {"available": image_check.available()},
            "weather": {"provider_setting": s.weather_provider, "last_live_error": weather.last_error()},
            "telegram": {"configured": bool(s.telegram_bot_token)},
            "whatsapp": {"configured": whatsapp.configured(), "missing": whatsapp.missing_settings(),
                         "display_number": s.whatsapp_display_number},
            "scheduler": scheduler_status(), "environment": s.app_env, "today": today().isoformat()}


@router.get("/evals")
def eval_results(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    path = BACKEND_DIR / "evals" / "results" / "latest.json"
    if not path.exists():
        return {"available": False, "message": "Run `python -m evals.run_evals` to produce results."}
    return {"available": True, **json.loads(path.read_text(encoding="utf-8"))}
