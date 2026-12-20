"""Inbound messaging webhooks (Telegram, WhatsApp). Authenticated by shared secrets, not JWT."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app import db as dbm
from app.channels import telegram, whatsapp
from app.config import get_settings
from app.db import get_db

router = APIRouter(prefix="/api", tags=["webhooks"])
log = logging.getLogger(__name__)
MAX_BODY = 256 * 1024


async def _json(request: Request) -> dict:
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "payload too large")
    try:
        data = await request.json()
    except ValueError as e:
        raise HTTPException(400, "invalid JSON") from e
    if not isinstance(data, dict):
        raise HTTPException(400, "invalid payload")
    return data


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(None),
                           db: Session = Depends(get_db)) -> dict:
    if not get_settings().telegram_bot_token:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Telegram bot is not configured")
    if not telegram.verify_secret(x_telegram_bot_api_secret_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "bad secret")
    update = await _json(request)
    try:
        res = telegram.handle_update(db, update, telegram.transcribe_voice)
        db.commit()
    except Exception:  # Telegram retries on errors; log and acknowledge so one bad update does not loop
        db.rollback()
        log.exception("telegram update failed")
        return {"ok": False}
    return {"ok": True, "handled": res.get("handled", False)}


@router.get("/whatsapp/webhook", response_class=PlainTextResponse)
def whatsapp_verify(mode: str | None = Query(None, alias="hub.mode"), token: str | None = Query(None, alias="hub.verify_token"),
                    challenge: str | None = Query(None, alias="hub.challenge", max_length=200)) -> str:
    out = whatsapp.verify(mode, token, challenge)
    if out is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "verification failed")
    return out


@router.post("/whatsapp/webhook")
async def whatsapp_webhook(request: Request, background: BackgroundTasks,
                           x_hub_signature_256: str | None = Header(None)) -> dict:
    """Meta calls this for every incoming message. Answer 200 at once and reply in the background:
    the agent (and an LLM) can take longer than Meta waits, and a slow answer makes Meta send it again."""
    if not whatsapp.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            f"WhatsApp is not configured (missing {', '.join(whatsapp.missing_settings())})")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "payload too large")
    if not whatsapp.valid_signature(body, x_hub_signature_256):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "bad signature")
    try:
        payload = json.loads(body)
    except ValueError as e:
        raise HTTPException(400, "invalid JSON") from e
    if not isinstance(payload, dict):
        raise HTTPException(400, "invalid payload")
    background.add_task(process_whatsapp, payload)
    return {"ok": True}


def process_whatsapp(payload: dict) -> None:
    db = dbm.SessionLocal()
    try:
        whatsapp.handle_payload(db, payload, whatsapp.transcribe_audio)
        db.commit()
    except Exception:  # log and move on: one bad message must not break the next
        db.rollback()
        log.exception("whatsapp message failed")
    finally:
        db.close()
