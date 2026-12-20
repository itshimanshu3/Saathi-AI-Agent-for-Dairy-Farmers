"""WhatsApp Cloud API channel.

A farmer messages the Saathi WhatsApp business number from the mobile number they registered with.
Saathi recognises them by that number (no link code), runs the same agent turn as the web chat and
replies, with Yes / No (and "Don't know") buttons when it is waiting for an answer.

Safety and reliability:
* Every webhook call must carry Meta's ``X-Hub-Signature-256`` (HMAC-SHA256 of the raw body with the app
  secret); calls without a valid signature are refused, so nobody can pose as a farmer.
* Meta re-sends a webhook it thinks was missed; message ids already handled are skipped, so a record is
  never saved twice.
* WhatsApp allows free-form messages only within 24 hours of the farmer's latest message. Replies are
  always inside that window; the morning digest is sent only when it is open (a pre-approved template
  would be needed otherwise; see BLOCKERS.md B8).

Needs a Meta app with WhatsApp, a phone number id, an access token, the app secret and a public HTTPS URL
for the webhook. Without them nothing is sent and the status screen says "not configured".
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import responses as R
from app.config import get_settings
from app.models import Farmer, utcnow

log = logging.getLogger(__name__)

TEXT_LIMIT = 4000        # WhatsApp allows 4096 characters per text message
BUTTON_BODY_LIMIT = 1024  # body of an interactive (button) message
WINDOW = timedelta(hours=24)

MSG = {
    "not_registered": ("This WhatsApp number is not registered with Saathi. Register in the Saathi app with this mobile number, then message again.",
                       "यह व्हाट्सऐप नंबर साथी में रजिस्टर नहीं है। इसी मोबाइल नंबर से साथी ऐप में रजिस्टर करें, फिर दोबारा संदेश भेजें।"),
    "welcome": ("Namaste {name}! This WhatsApp number is now connected to Saathi. Send milk records or ask about your animals here.",
                "नमस्ते {name}! यह व्हाट्सऐप नंबर अब साथी से जुड़ गया है। यहाँ दूध का हिसाब भेजें या अपने पशुओं के बारे में पूछें।"),
    "voice_off": ("I cannot understand voice messages right now. Please type your message (English or Hindi).",
                  "अभी मैं वॉइस मैसेज नहीं समझ सकता। कृपया अपना संदेश लिखकर भेजें (हिंदी या अंग्रेज़ी)।"),
    "unsupported": ("Right now I can only understand text messages (and voice, if it is turned on).",
                    "अभी मैं सिर्फ़ लिखे हुए संदेश (और चालू होने पर वॉइस) समझ सकता हूँ।"),
    "choose": ("Please choose an answer:", "कृपया जवाब चुनें:"),
}
# The answer each button sends back is ordinary text the agent already understands.
BUTTONS = {
    "en": [("yes", "Yes"), ("no", "No"), ("not sure", "Don't know")],
    "hi": [("हाँ", "हाँ"), ("नहीं", "नहीं"), ("पता नहीं", "पता नहीं")],
}

Sender = Callable[[dict], tuple[bool, str]]
_sender: Sender | None = None


def set_sender(fn: Sender | None) -> None:
    """Replace the network sender (tests). ``fn`` gets the full message body and returns (ok, info)."""
    global _sender
    _sender = fn


def _t(key: str, lang: str | None, **kw: str) -> str:
    en, hi = MSG[key]
    if lang is None:  # unknown sender: say it in both languages
        return f"{en}\n\n{hi}".format(**kw)
    return (hi if R.norm(lang) == "hi" else en).format(**kw)


# ------------------------------------------------------------------ configuration and webhook security
def configured() -> bool:
    s = get_settings()
    return bool(s.whatsapp_token and s.whatsapp_phone_number_id and s.whatsapp_app_secret)


def missing_settings() -> list[str]:
    s = get_settings()
    names = {"WHATSAPP_TOKEN": s.whatsapp_token, "WHATSAPP_PHONE_NUMBER_ID": s.whatsapp_phone_number_id,
             "WHATSAPP_APP_SECRET": s.whatsapp_app_secret}
    return [k for k, v in names.items() if not v]


def verify(mode: str | None, token: str | None, challenge: str | None) -> str | None:
    """Meta's one-time webhook handshake (GET)."""
    expected = get_settings().whatsapp_verify_token
    if not expected or (expected == "change-me-whatsapp" and get_settings().is_production):
        return None
    if mode == "subscribe" and token and challenge and hmac.compare_digest(token, expected):
        return challenge
    return None


def valid_signature(body: bytes, header: str | None) -> bool:
    """True when ``X-Hub-Signature-256`` is the HMAC-SHA256 of the raw body with the app secret."""
    secret = get_settings().whatsapp_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), expected)


# ------------------------------------------------------------------ sending
def _graph(path: str) -> str:
    s = get_settings()
    return f"https://graph.facebook.com/{s.whatsapp_api_version}/{path}"


def _post(body: dict) -> tuple[bool, str]:
    if _sender:
        return _sender(body)
    s = get_settings()
    if not (s.whatsapp_token and s.whatsapp_phone_number_id):
        return False, "whatsapp not configured"
    try:
        r = httpx.post(_graph(f"{s.whatsapp_phone_number_id}/messages"), timeout=15,
                       headers={"Authorization": f"Bearer {s.whatsapp_token}"}, json=body)
    except httpx.HTTPError as e:
        return False, f"network error: {type(e).__name__}"
    if r.status_code == 200:
        return True, "sent"
    try:
        err = r.json().get("error", {})
    except ValueError:
        err = {}
    if err.get("code") == 131047:
        return False, "outside WhatsApp's 24-hour window"
    return False, f"status {r.status_code}: {str(err.get('message') or r.text)[:200]}"


def _base(to: str) -> dict:
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}


def split_text(text: str, limit: int = TEXT_LIMIT) -> list[str]:
    """Cut a long reply into WhatsApp-sized pieces, at line breaks where possible."""
    parts: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        parts.append(rest)
    return parts


def send_text(to: str, text: str) -> tuple[bool, str]:
    ok, info = True, "empty"
    for part in split_text(text):
        ok, info = _post({**_base(to), "type": "text", "text": {"body": part, "preview_url": False}})
        if not ok:
            break
    return ok, info


def send_buttons(to: str, text: str, lang: str, three: bool) -> tuple[bool, str]:
    """Send ``text`` with Yes / No (and Don't know) reply buttons."""
    lang = R.norm(lang)
    buttons = BUTTONS[lang][:3 if three else 2]
    parts = split_text(text)
    if parts and len(parts[-1]) <= BUTTON_BODY_LIMIT:
        lead, body = parts[:-1], parts[-1]  # the question itself carries the buttons
    else:
        lead, body = parts, _t("choose", lang)  # too long for a button message: send it, then a short prompt
    for part in lead:
        ok, info = send_text(to, part)
        if not ok:
            return ok, info
    return _post({**_base(to), "type": "interactive", "interactive": {
        "type": "button", "body": {"text": body},
        "action": {"buttons": [{"type": "reply", "reply": {"id": answer, "title": title}} for answer, title in buttons]}}})


# ------------------------------------------------------------------ receiving
_seen: OrderedDict[str, None] = OrderedDict()
_seen_lock = threading.Lock()
_turn_lock = threading.Lock()  # one message at a time, so a farmer's conversation state never races


def _first_time(message_id: str | None) -> bool:
    if not message_id:
        return True
    with _seen_lock:
        if message_id in _seen:
            return False
        _seen[message_id] = None
        while len(_seen) > 5000:
            _seen.popitem(last=False)
        return True


def reset_seen() -> None:
    with _seen_lock:
        _seen.clear()


def _digits(p: str) -> str:
    return "".join(c for c in p if c.isdigit())


def find_farmer(db: Session, wa_id: str) -> Farmer | None:
    """The farmer this WhatsApp sender is: by saved WhatsApp id, else by the registered mobile number."""
    farmer = db.scalar(select(Farmer).where(Farmer.whatsapp_id == wa_id))
    if farmer is not None:
        return farmer
    last10 = _digits(wa_id)[-10:]
    if len(last10) != 10:
        return None
    matches = [f for f in db.scalars(select(Farmer).where(Farmer.phone.like(f"%{last10}"))) if _digits(f.phone)[-10:] == last10]
    return matches[0] if len(matches) == 1 else None


def _message_text(msg: dict, farmer: Farmer, transcribe: Callable[[dict, str], str | None] | None) -> tuple[str | None, str]:
    kind = msg.get("type", "")
    if kind == "text":
        return (msg.get("text") or {}).get("body"), "text"
    if kind == "interactive":
        it = msg.get("interactive") or {}
        reply = it.get("button_reply") or it.get("list_reply") or {}
        return reply.get("id") or reply.get("title"), "button"
    if kind == "button":  # quick-reply button of a template message
        b = msg.get("button") or {}
        return b.get("payload") or b.get("text"), "button"
    if kind == "audio":
        return (transcribe(msg, R.norm(farmer.language)) if transcribe else None), "voice"
    return None, kind


def handle_payload(db: Session, payload: dict, transcribe: Callable[[dict, str], str | None] | None = None,
                   now: datetime | None = None) -> list[dict]:
    """Process one webhook delivery. Returns a small report per message. Caller commits."""
    from app.agent.graph import run_turn

    now = now or utcnow()
    out: list[dict] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:  # "statuses" (sent / delivered / read) are ignored
                sender = str(msg.get("from") or "")
                if not sender or not _first_time(msg.get("id")):
                    out.append({"from": sender, "handled": False, "reason": "duplicate" if sender else "no sender"})
                    continue
                with _turn_lock:
                    out.append(_handle_message(db, msg, sender, transcribe, now, run_turn))
    return out


def _handle_message(db: Session, msg: dict, sender: str, transcribe, now: datetime, run_turn) -> dict:
    farmer = find_farmer(db, sender)
    if farmer is None:
        ok, info = send_text(sender, _t("not_registered", None))
        return {"from": sender, "handled": True, "registered": False, "sent": ok, "info": info}
    first_contact = farmer.whatsapp_id != sender
    if first_contact:
        other = db.scalar(select(Farmer).where(Farmer.whatsapp_id == sender, Farmer.id != farmer.id))
        if other is not None:
            other.whatsapp_id = None
        farmer.whatsapp_id = sender
    farmer.whatsapp_last_inbound_at = now
    db.flush()

    text, kind = _message_text(msg, farmer, transcribe)
    if not text:
        key = "voice_off" if kind == "voice" else "unsupported"
        ok, info = send_text(sender, _t(key, farmer.language))
        return {"from": sender, "handled": True, "farmer_id": farmer.id, "reason": kind, "sent": ok, "info": info}
    if first_contact:
        send_text(sender, _t("welcome", farmer.language, name=farmer.name.split()[0]))

    res = run_turn(db, farmer, text, channel="whatsapp")
    pending = res.get("pending")
    if pending in ("confirm", "triage"):
        ok, info = send_buttons(sender, res["reply"], res["lang"], three=pending == "triage")
    else:
        ok, info = send_text(sender, res["reply"])
    return {"from": sender, "handled": True, "farmer_id": farmer.id, "kind": kind, "reply": res["reply"],
            "pending": pending, "sent": ok, "info": info, "route": res.get("route")}


def transcribe_audio(msg: dict, lang: str) -> str | None:
    """Download a WhatsApp voice note and transcribe it with the configured STT provider (if any)."""
    from app.services import stt

    s = get_settings()
    media_id = (msg.get("audio") or {}).get("id")
    if not (media_id and s.whatsapp_token and stt.available()):
        return None
    headers = {"Authorization": f"Bearer {s.whatsapp_token}"}
    try:
        meta = httpx.get(_graph(media_id), headers=headers, timeout=15)
        meta.raise_for_status()
        url = meta.json().get("url")
        if not url:
            return None
        audio = httpx.get(url, headers=headers, timeout=30)
        audio.raise_for_status()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("whatsapp voice download failed: %s", e)
        return None
    return stt.transcribe(audio.content, suffix=".ogg", language=lang)


# ------------------------------------------------------------------ morning digest
def window_open(farmer: Farmer, now: datetime | None = None) -> bool:
    last = farmer.whatsapp_last_inbound_at
    return bool(farmer.whatsapp_id and last and (now or utcnow()) - last < WINDOW)


def deliver_digest(farmer: Farmer, text: str, now: datetime | None = None) -> tuple[bool, str]:
    if not farmer.whatsapp_id:
        return False, "no WhatsApp number yet"
    if not window_open(farmer, now):
        return False, "outside WhatsApp's 24-hour window (farmer has not messaged in the last 24 hours)"
    return send_text(farmer.whatsapp_id, text)
