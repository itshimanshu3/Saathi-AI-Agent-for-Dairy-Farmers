"""WhatsApp channel: webhook security, farmer recognition, replies with buttons, duplicates, digest window.

Everything runs against a fake WhatsApp: no Meta account or network is used.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import db as dbm
from app.agent import digest
from app.channels import whatsapp
from app.config import get_settings
from app.models import Farmer, MilkRecord, utcnow
from app.seed import DEMO_PHONE
from tests.conftest import TODAY

WA_ID = "91" + DEMO_PHONE  # how WhatsApp writes the demo farmer's Indian number
SECRET = "test-app-secret"


@pytest.fixture
def wa(monkeypatch):
    """Configure WhatsApp with test values and capture everything Saathi sends."""
    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_token", "test-token")
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "123456")
    monkeypatch.setattr(s, "whatsapp_app_secret", SECRET)
    sent: list[dict] = []

    def fake_send(body):
        sent.append(body)
        return True, "sent"

    whatsapp.set_sender(fake_send)
    whatsapp.reset_seen()
    yield sent
    whatsapp.set_sender(None)
    whatsapp.reset_seen()


_ids = iter(range(1, 10_000))


def text_msg(body, frm=WA_ID, id_=None):
    return {"from": frm, "id": id_ or f"wamid.{next(_ids)}", "timestamp": "1765260000", "type": "text", "text": {"body": body}}


def button_msg(answer, frm=WA_ID):
    return {"from": frm, "id": f"wamid.{next(_ids)}", "type": "interactive",
            "interactive": {"type": "button_reply", "button_reply": {"id": answer, "title": answer}}}


def payload(*msgs, statuses=None):
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "123456"}}
    if msgs:
        value["messages"] = list(msgs)
    if statuses:
        value["statuses"] = statuses
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": value}]}]}


def sign(body: bytes, secret=SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def texts(sent):
    out = []
    for b in sent:
        if b["type"] == "text":
            out.append(b["text"]["body"])
        else:
            out.append(b["interactive"]["body"]["text"])
    return out


def buttons(body):
    return [(b["reply"]["id"], b["reply"]["title"]) for b in body["interactive"]["action"]["buttons"]]


def milk(db, farmer, name="Gauri"):
    from app.models import Animal

    a = db.scalar(select(Animal).where(Animal.farmer_id == farmer.id, Animal.name == name))
    return db.scalar(select(MilkRecord).where(MilkRecord.animal_id == a.id, MilkRecord.date == TODAY, MilkRecord.session == "morning"))


# ------------------------------------------------------------------ webhook security
def test_webhook_refused_when_not_configured(client):
    r = client.post("/api/whatsapp/webhook", content=b"{}")
    assert r.status_code == 503 and "WHATSAPP_APP_SECRET" in r.json()["detail"]


def test_webhook_needs_metas_signature(client, wa):
    body = json.dumps(payload(text_msg("hello"))).encode()
    assert client.post("/api/whatsapp/webhook", content=body).status_code == 403
    bad = client.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sign(body, "wrong-secret")})
    assert bad.status_code == 403
    assert wa == []  # nothing was processed or sent

    ok = client.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert ok.status_code == 200 and ok.json() == {"ok": True}
    assert len(wa) == 2 and "connected to Saathi" in texts(wa)[0]  # processed in the background: welcome + reply
    with dbm.SessionLocal() as s:
        assert s.scalar(select(Farmer).where(Farmer.phone == DEMO_PHONE)).whatsapp_id == WA_ID


def test_signature_check():
    s = get_settings()
    old = s.whatsapp_app_secret
    s.whatsapp_app_secret = SECRET
    try:
        assert whatsapp.valid_signature(b"abc", sign(b"abc"))
        assert not whatsapp.valid_signature(b"abc", sign(b"abd"))
        assert not whatsapp.valid_signature(b"abc", None)
        assert not whatsapp.valid_signature(b"abc", "md5=123")
    finally:
        s.whatsapp_app_secret = old


# ------------------------------------------------------------------ conversation
def test_first_message_links_the_farmer_by_mobile_number(db, farmer, wa):
    res = whatsapp.handle_payload(db, payload(text_msg("hello")))
    assert res[0]["handled"] and res[0]["farmer_id"] == farmer.id
    assert farmer.whatsapp_id == WA_ID and farmer.whatsapp_last_inbound_at is not None
    assert "connected to Saathi" in texts(wa)[0] and len(wa) == 2
    whatsapp.handle_payload(db, payload(text_msg("hello")))
    assert len(wa) == 3  # no second welcome


def test_milk_record_asks_with_buttons_and_yes_saves_it(db, farmer, wa):
    whatsapp.handle_payload(db, payload(text_msg("Gauri gave 6 litres this morning")))
    ask = wa[-1]
    assert ask["type"] == "interactive" and "Shall I save this?" in ask["interactive"]["body"]["text"]
    assert buttons(ask) == [("yes", "Yes"), ("no", "No")]
    assert milk(db, farmer) is None  # nothing saved before the farmer says yes

    whatsapp.handle_payload(db, payload(button_msg("yes")))
    db.flush()
    assert milk(db, farmer).litres == 6.0 and "Saved" in texts(wa)[-1]


def test_hindi_farmer_gets_hindi_buttons(db, farmer, wa):
    farmer.language = "hi"
    db.flush()
    whatsapp.handle_payload(db, payload(text_msg("गौरी ने सुबह 6 लीटर दूध दिया")))
    ask = wa[-1]
    assert "सेव करूँ?" in ask["interactive"]["body"]["text"]
    assert buttons(ask) == [("हाँ", "हाँ"), ("नहीं", "नहीं")]
    whatsapp.handle_payload(db, payload(button_msg("हाँ")))
    db.flush()
    assert milk(db, farmer).litres == 6.0


def test_health_question_offers_dont_know(db, wa):
    whatsapp.handle_payload(db, payload(text_msg("Gauri is not eating")))
    assert buttons(wa[-1]) == [("yes", "Yes"), ("no", "No"), ("not sure", "Don't know")]


def test_emergency_reply_names_1962(db, wa):
    whatsapp.handle_payload(db, payload(text_msg("Gauri cannot stand up and is breathing very fast")))
    assert "1962" in texts(wa)[-1]


def test_a_resent_message_is_handled_once(db, farmer, wa):
    msg = text_msg("Gauri gave 6 litres this morning", id_="wamid.same")
    whatsapp.handle_payload(db, payload(msg))
    n = len(wa)
    res = whatsapp.handle_payload(db, payload(msg))  # Meta delivers the same message again
    assert res[0]["reason"] == "duplicate" and len(wa) == n


def test_unknown_number_is_told_to_register(db, wa):
    res = whatsapp.handle_payload(db, payload(text_msg("hello", frm="919999999999")))
    assert res[0]["registered"] is False
    assert "not registered" in texts(wa)[0] and "रजिस्टर" in texts(wa)[0]


def test_voice_note_without_speech_to_text(db, farmer, wa):
    farmer.whatsapp_id = WA_ID  # already connected, so no welcome
    db.flush()
    audio = {"from": WA_ID, "id": "wamid.voice", "type": "audio", "audio": {"id": "media1", "voice": True}}
    res = whatsapp.handle_payload(db, payload(audio), transcribe=lambda m, lang: None)
    assert res[0]["reason"] == "voice" and "voice messages" in texts(wa)[-1]


def test_voice_note_is_transcribed_and_answered(db, farmer, wa):
    farmer.whatsapp_id = WA_ID
    db.flush()
    audio = {"from": WA_ID, "id": "wamid.voice2", "type": "audio", "audio": {"id": "media2", "voice": True}}
    whatsapp.handle_payload(db, payload(audio), transcribe=lambda m, lang: "Gauri gave 6 litres this morning")
    assert "Shall I save this?" in texts(wa)[-1]


def test_delivery_receipts_are_ignored(db, wa):
    assert whatsapp.handle_payload(db, payload(statuses=[{"id": "wamid.1", "status": "read"}])) == []
    assert wa == []


# ------------------------------------------------------------------ sending
def test_long_text_is_split():
    text = "\n".join(f"line {i} " + "x" * 90 for i in range(100))
    parts = whatsapp.split_text(text)
    assert len(parts) > 1 and all(len(p) <= whatsapp.TEXT_LIMIT for p in parts)
    assert "".join(parts).replace("\n", "") == text.replace("\n", "")


def test_long_question_gets_a_short_button_message(wa):
    whatsapp.send_buttons(WA_ID, "x" * 1500, "en", three=False)
    assert wa[0]["type"] == "text" and wa[1]["type"] == "interactive"
    assert wa[1]["interactive"]["body"]["text"] == "Please choose an answer:"


def test_closed_window_error_is_explained(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_token", "t")
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "123456")

    def fake_post(url, **kw):
        assert url == "https://graph.facebook.com/v26.0/123456/messages"
        return httpx.Response(400, json={"error": {"code": 131047, "message": "Re-engagement message"}})

    monkeypatch.setattr(whatsapp.httpx, "post", fake_post)
    assert whatsapp.send_text(WA_ID, "hi") == (False, "outside WhatsApp's 24-hour window")


# ------------------------------------------------------------------ morning digest
def test_digest_goes_to_whatsapp_inside_the_24_hour_window(db, farmer, wa):
    farmer.whatsapp_id = WA_ID
    farmer.whatsapp_last_inbound_at = utcnow() - timedelta(hours=3)
    db.flush()
    res = digest.run_digest(db, farmer, TODAY, force=True)
    assert "whatsapp" in res["delivered"] and wa and wa[-1]["type"] == "text"


def test_digest_is_not_sent_outside_the_window(db, farmer, wa):
    farmer.whatsapp_id = WA_ID
    farmer.whatsapp_last_inbound_at = utcnow() - timedelta(hours=30)
    db.flush()
    res = digest.run_digest(db, farmer, TODAY, force=True)
    assert "whatsapp" not in res["delivered"] and wa == []


# ------------------------------------------------------------------ app surfaces
def test_status_and_profile_show_whatsapp(client, auth, db, farmer, wa):
    st = client.get("/api/system/status", headers=auth).json()["whatsapp"]
    assert st["configured"] is True and st["missing"] == []
    assert client.get("/api/auth/me", headers=auth).json()["whatsapp_linked"] is False


def test_farmer_can_disconnect_whatsapp(client, auth, wa):
    with dbm.SessionLocal() as s:
        whatsapp.handle_payload(s, payload(text_msg("hello")))
        s.commit()
    assert client.get("/api/auth/me", headers=auth).json()["whatsapp_linked"] is True
    assert client.delete("/api/settings/whatsapp", headers=auth).status_code == 204
    assert client.get("/api/auth/me", headers=auth).json()["whatsapp_linked"] is False
    with dbm.SessionLocal() as s:
        f = s.scalar(select(Farmer).where(Farmer.phone == DEMO_PHONE))
        assert f.whatsapp_id is None and not whatsapp.window_open(f)  # no more digests until they message again
