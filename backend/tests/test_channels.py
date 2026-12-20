"""Telegram channel (fake sender, no network), webhook security, scheduler, MCP tools, image/STT stubs."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.channels import telegram
from app.config import get_settings
from app.models import Farmer
from tests.conftest import TODAY


@pytest.fixture
def sent():
    out = []
    telegram.set_sender(lambda chat_id, text, markup=None: (out.append((chat_id, text, markup)) or (True, "sent")))
    yield out
    telegram.set_sender(None)


def upd(chat_id, text):
    return {"update_id": 1, "message": {"message_id": 1, "chat": {"id": chat_id}, "text": text}}


def test_unlinked_chat_is_asked_to_link(db, sent):
    res = telegram.handle_update(db, upd(555, "Gauri ne 6 litre diya"))
    assert res["linked"] is False and "/link" in sent[-1][1]


def test_link_then_chat_with_buttons(db, farmer, sent):
    res = telegram.handle_update(db, upd(777, "/start DEMO42"))
    db.commit()
    assert res["linked"] and db.get(Farmer, farmer.id).telegram_chat_id == "777"
    assert db.get(Farmer, farmer.id).telegram_link_code is None, "link codes are one-time"
    res = telegram.handle_update(db, upd(777, "Gauri ne aaj subah 6 litre diya"))
    db.commit()
    assert res["route"] == "supervisor" and sent[-1][2]["inline_keyboard"], "confirmation must offer yes/no buttons"
    cb = {"update_id": 2, "callback_query": {"id": "x", "data": "haan", "message": {"chat": {"id": 777}}}}
    res = telegram.handle_update(db, cb)
    db.commit()
    assert "Saved:" in res["reply"]


def test_bad_link_code(db, sent):
    res = telegram.handle_update(db, upd(1, "/link ZZZZZZ"))
    assert res["linked"] is False and "wrong" in sent[-1][1] and "गलत" in sent[-1][1]  # language unknown: both


def test_voice_without_stt(db, farmer, sent):
    farmer.telegram_chat_id = "888"
    db.commit()
    res = telegram.handle_update(db, {"update_id": 3, "message": {"chat": {"id": 888}, "voice": {"file_id": "abc"}}},
                                 transcribe=lambda m: None)
    assert res["voice"] == "unavailable"


def test_voice_with_transcriber(db, farmer, sent):
    farmer.telegram_chat_id = "889"
    db.commit()
    res = telegram.handle_update(db, {"update_id": 4, "message": {"chat": {"id": 889}, "voice": {"file_id": "abc"}}},
                                 transcribe=lambda m: "Lakshmi ki agli garmi kab hai")
    assert "Lakshmi" in res["reply"]


def test_send_without_token_is_noop(monkeypatch):
    telegram.set_sender(None)
    ok, info = telegram.send_message("1", "hi")
    assert not ok and "not configured" in info


def test_webhook_secret_enforced(client, monkeypatch, sent):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "123:fake")
    assert client.post("/api/telegram/webhook", json=upd(5, "hi")).status_code == 403
    assert client.post("/api/telegram/webhook", json=upd(5, "hi"),
                       headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    r = client.post("/api/telegram/webhook", json=upd(5, "/link DEMO42"),
                    headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret"})
    assert r.status_code == 200 and r.json()["ok"]


def test_digest_delivered_to_linked_telegram(db, farmer, sent):
    from app.agent.digest import run_digest

    farmer.telegram_chat_id = "999"
    db.commit()
    res = run_digest(db, farmer, TODAY)
    assert "telegram" in res["delivered"] and sent[-1][0] == "999"


def test_scheduler_start_and_status(monkeypatch):
    from app import scheduler

    s = get_settings()
    monkeypatch.setattr(s, "scheduler_enabled", True)
    scheduler.start()
    try:
        st = scheduler.scheduler_status()
        assert st["running"] and st["next_run"] and st["digest_time"].startswith("06:00")
    finally:
        scheduler.shutdown()
    assert scheduler.scheduler_status()["running"] is False


def test_scheduler_job_runs_for_all_farmers(fresh_db):
    from app import scheduler
    from app.db import SessionLocal
    from app.models import Message

    res = scheduler.morning_job()
    assert {r["farmer_id"] for r in res} == {1, 2}
    with SessionLocal() as db:
        n = db.scalars(select(Message).where(Message.channel == "digest")).all()
        assert len(n) == 2
    again = scheduler.morning_job()
    assert all(r.get("skipped") for r in again)


def test_mcp_tools_read_only(db, farmer):
    from app import mcp_server

    herd = mcp_server.herd_overview_for(db, farmer)
    assert "Gauri" in herd
    assert "Gauri" in mcp_server.animal_profile_for(db, farmer, "Gauri")
    assert "mastitis" in mcp_server.search_guidelines_impl("thanela").lower()
