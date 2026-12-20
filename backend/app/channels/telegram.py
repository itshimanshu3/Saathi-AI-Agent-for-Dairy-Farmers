"""Telegram bot channel: webhook/polling update handler and message sender.

The bot needs TELEGRAM_BOT_TOKEN (BotFather). Without it every send is a no-op that reports
"not configured", and the handler can still be exercised in tests with a fake sender.
Farmers link their chat to their account with the 6-character code from the web Settings page:
``/start CODE`` or ``/link CODE``.
"""

from __future__ import annotations

import hmac
import logging
import re
import secrets
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Farmer

log = logging.getLogger(__name__)
API = "https://api.telegram.org"
DEFAULT_SECRET = "change-me-telegram"  # noqa: S105 - placeholder; refused when APP_ENV=production

Sender = Callable[[str, str, dict | None], tuple[bool, str]]
_sender: Sender | None = None

LINK_RX = re.compile(r"^/(start|link)\s+([A-Za-z0-9]{6})\s*$")
# (English, Hindi). Before a chat is linked the farmer's language is unknown, so both are sent.
MSG = {
    "linked": ("✅ Your Telegram is now linked to {name}'s account. Send milk records or ask questions here.",
               "✅ आपका टेलीग्राम {name} जी के खाते से जुड़ गया। अब यहाँ दूध लिखवाइए या सवाल पूछिए।"),
    "bad_code": ("This code is wrong or expired. Get a new code from the Settings page on the website and send '/link CODE'.",
                 "कोड गलत है या पुराना हो गया। वेबसाइट के सेटिंग्स पेज से नया कोड लेकर '/link CODE' भेजें।"),
    "not_linked": ("Hello! First link your account: send the code from the Settings page on the website — '/link CODE'.",
                   "नमस्ते! पहले अपना खाता जोड़ें: वेबसाइट के सेटिंग्स पेज पर मिला कोड भेजें — '/link CODE'।"),
    "voice_off": ("I cannot understand voice messages right now. Please type your message (English or Hindi).",
                  "अभी वॉइस मैसेज समझ नहीं पा रहा। कृपया लिखकर भेजें (हिंदी या अंग्रेज़ी)।"),
    "unsupported": ("Right now I can only understand text (and voice, if it is turned on).",
                    "अभी सिर्फ़ टेक्स्ट (और चालू हो तो वॉइस) समझ सकता हूँ।"),
}


def _msg(key: str, lang: str | None = None, **kw: str) -> str:
    """Message in the farmer's language; both languages when the farmer is not known yet."""
    en, hi = MSG[key]
    if lang is None:
        return f"{en}\n{hi}".format(**kw)
    return (hi if lang == "hi" else en).format(**kw)


def set_sender(fn: Sender | None) -> None:
    """Replace the HTTP sender (tests)."""
    global _sender
    _sender = fn


def _http_send(chat_id: str, text: str, reply_markup: dict | None) -> tuple[bool, str]:
    token = get_settings().telegram_bot_token
    if not token:
        return False, "telegram not configured"
    body: dict[str, Any] = {"chat_id": chat_id, "text": text[:4000]}
    if reply_markup:
        body["reply_markup"] = reply_markup
    try:
        r = httpx.post(f"{API}/bot{token}/sendMessage", json=body, timeout=15)
        ok = r.status_code == 200 and r.json().get("ok", False)
        return ok, "sent" if ok else f"telegram error {r.status_code}"
    except httpx.HTTPError as e:
        return False, f"network error: {type(e).__name__}"


def send_message(chat_id: str, text: str, reply_markup: dict | None = None) -> tuple[bool, str]:
    fn = _sender or _http_send
    return fn(str(chat_id), text, reply_markup)


def yes_no_keyboard(lang: str) -> dict:
    yes, no = ("हाँ ✅", "नहीं ❌") if lang == "hi" else ("Yes ✅", "No ❌")
    return {"inline_keyboard": [[{"text": yes, "callback_data": "haan"}, {"text": no, "callback_data": "nahi"}]]}


def verify_secret(header_value: str | None) -> bool:
    expected = get_settings().telegram_webhook_secret
    if not expected or (expected == DEFAULT_SECRET and get_settings().is_production):
        return False
    if not header_value:
        return False
    return hmac.compare_digest(header_value.encode(), expected.encode())


def new_link_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def _extract(update: dict) -> tuple[str | None, str | None, str]:
    """Return (chat_id, text, kind) from a Telegram update."""
    if "callback_query" in update:
        cq = update["callback_query"]
        chat = (cq.get("message") or {}).get("chat") or {}
        return (str(chat.get("id")) if chat.get("id") is not None else None), cq.get("data"), "callback"
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = str(chat["id"]) if "id" in chat else None
    if "text" in msg:
        return chat_id, msg["text"], "text"
    if "voice" in msg or "audio" in msg:
        return chat_id, None, "voice"
    return chat_id, None, "other"


def handle_update(db: Session, update: dict, transcribe: Callable[[dict], str | None] | None = None) -> dict:
    """Process one update. Returns a small report (used by tests and logs). Caller commits."""
    from app.agent.graph import run_turn

    chat_id, text, kind = _extract(update)
    if not chat_id:
        return {"handled": False, "reason": "no chat"}
    if kind == "text" and text:
        m = LINK_RX.match(text.strip())
        if m:
            farmer = db.scalar(select(Farmer).where(Farmer.telegram_link_code == m.group(2).upper()))
            if farmer is None:
                send_message(chat_id, _msg("bad_code"))
                return {"handled": True, "linked": False}
            other = db.scalar(select(Farmer).where(Farmer.telegram_chat_id == chat_id, Farmer.id != farmer.id))
            if other is not None:
                other.telegram_chat_id = None
            farmer.telegram_chat_id = chat_id
            farmer.telegram_link_code = None  # one-time code
            db.flush()
            send_message(chat_id, _msg("linked", farmer.language, name=farmer.name.split()[0]))
            return {"handled": True, "linked": True, "farmer_id": farmer.id}
    farmer = db.scalar(select(Farmer).where(Farmer.telegram_chat_id == chat_id))
    if farmer is None:
        send_message(chat_id, _msg("not_linked"))
        return {"handled": True, "linked": False}
    if kind == "voice":
        msg = update.get("message") or {}
        text = transcribe(msg) if transcribe else None
        if not text:
            send_message(chat_id, _msg("voice_off", farmer.language))
            return {"handled": True, "voice": "unavailable"}
    if not text:
        send_message(chat_id, _msg("unsupported", farmer.language))
        return {"handled": True, "reason": kind}
    res = run_turn(db, farmer, text, channel="telegram")
    markup = yes_no_keyboard(res["lang"]) if res.get("pending") in ("confirm", "triage") else None
    ok, info = send_message(chat_id, res["reply"], markup)
    return {"handled": True, "farmer_id": farmer.id, "reply": res["reply"], "sent": ok, "info": info, "route": res["route"]}


def transcribe_voice(msg: dict) -> str | None:
    """Download a Telegram voice note and transcribe it with the configured STT provider."""
    from app.services import stt

    token = get_settings().telegram_bot_token
    if not token or not stt.available():
        return None
    file_id = (msg.get("voice") or msg.get("audio") or {}).get("file_id")
    if not file_id:
        return None
    try:
        meta = httpx.get(f"{API}/bot{token}/getFile", params={"file_id": file_id}, timeout=15).json()
        path = meta["result"]["file_path"]
        audio = httpx.get(f"{API}/file/bot{token}/{path}", timeout=30).content
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.warning("telegram voice download failed: %s", e)
        return None
    return stt.transcribe(audio, suffix=".ogg")


def poll_forever(session_factory, stop: Callable[[], bool] = lambda: False) -> None:  # pragma: no cover - needs network
    """Long-polling loop for local use (no public URL needed). Run: python -m app.channels.telegram"""
    token = get_settings().telegram_bot_token
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env first (see BLOCKERS.md B2).")
    offset = 0
    httpx.post(f"{API}/bot{token}/deleteWebhook", timeout=15)
    while not stop():
        try:
            r = httpx.get(f"{API}/bot{token}/getUpdates", params={"timeout": 50, "offset": offset}, timeout=60).json()
        except httpx.HTTPError as e:
            log.warning("telegram polling error: %s", e)
            continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            with session_factory() as db:
                try:
                    handle_update(db, upd, transcribe_voice)
                    db.commit()
                except Exception:
                    db.rollback()
                    log.exception("telegram update failed")


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO)
    from app.db import SessionLocal

    poll_forever(SessionLocal)
