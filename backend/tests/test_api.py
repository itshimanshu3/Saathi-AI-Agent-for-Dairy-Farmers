"""API tests: auth, access control, validation, herd CRUD, chat, planner, settings, webhooks."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app import seed
from tests.conftest import TODAY


# ------------------------------------------------------------------ auth
def test_register_login_me(client):
    r = client.post("/api/auth/register", json={"name": "Test Kisan", "phone": "+91 98765 43210", "password": "strong-pass-1",
                                                 "village": "Amla", "district": "Betul"})
    assert r.status_code == 201, r.text
    assert r.json()["farmer"]["phone"] == "9876543210"
    assert "password" not in str(r.json()) and "password_hash" not in str(r.json())
    tok = client.post("/api/auth/login", json={"phone": "9876543210", "password": "strong-pass-1"}).json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200 and me.json()["name"] == "Test Kisan"


@pytest.mark.parametrize("body", [
    {"name": "A", "phone": "9876543210", "password": "strong-pass-1"},
    {"name": "Valid", "phone": "12345", "password": "strong-pass-1"},
    {"name": "Valid", "phone": "9876543210", "password": "short"},
    {"name": "Valid", "phone": "9876543210", "password": "strong-pass-1", "is_admin": True},
])
def test_register_validation(client, body):
    assert client.post("/api/auth/register", json=body).status_code == 422


def test_duplicate_phone(client):
    r = client.post("/api/auth/register", json={"name": "Dup", "phone": seed.DEMO_PHONE, "password": "strong-pass-1"})
    assert r.status_code == 409


def test_login_wrong_password_and_rate_limit(client):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"phone": seed.DEMO_PHONE, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"phone": seed.DEMO_PHONE, "password": "demo-pass-123"}).status_code == 429


@pytest.mark.parametrize("path", ["/api/animals", "/api/dashboard", "/api/chat/history", "/api/agent/runs", "/api/system/status"])
def test_requires_auth(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_tampered_token_rejected(client, auth):
    tok = auth["Authorization"].split()[1]
    bad = tok[:-2] + ("aa" if tok[-2:] != "aa" else "bb")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


# ------------------------------------------------------------------ herd + isolation
def test_animals_list_and_detail(client, auth):
    rows = client.get("/api/animals", headers=auth).json()
    assert {r["name"] for r in rows} >= {"Gauri", "Lakshmi", "Bhuri"}
    gauri = next(r for r in rows if r["name"] == "Gauri")
    d = client.get(f"/api/animals/{gauri['id']}", headers=auth).json()
    assert d["tag_id"] and d["breeding"]["state"] == "inseminated" and d["vaccine_plan"]
    m = client.get(f"/api/animals/{gauri['id']}/milk?days=30", headers=auth).json()
    assert m["series"] and m["yield_check"]["flagged"] and len(m["forecast"]["points"]) == 7


def test_cannot_access_other_farmers_animals(client, auth, other_auth):
    theirs = client.get("/api/animals", headers=other_auth).json()
    aid = theirs[0]["id"]
    assert client.get(f"/api/animals/{aid}", headers=auth).status_code == 404
    assert client.patch(f"/api/animals/{aid}", json={"name": "Hacked"}, headers=auth).status_code == 404
    assert client.delete(f"/api/animals/{aid}", headers=auth).status_code == 404
    assert client.post(f"/api/animals/{aid}/milk", json={"date": TODAY.isoformat(), "session": "morning", "litres": 5},
                       headers=auth).status_code == 404
    mine = {r["name"] for r in client.get("/api/animals", headers=auth).json()}
    assert "Sundari" not in mine


def test_create_update_delete_animal(client, auth):
    body = {"tag_id": "999988887777", "name": "Kamla", "species": "buffalo", "breed": "Murrah", "status": "milking",
            "lactation_number": 1, "weight_kg": 450}
    r = client.post("/api/animals", json=body, headers=auth)
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert client.post("/api/animals", json=body, headers=auth).status_code == 409
    assert client.patch(f"/api/animals/{aid}", json={"weight_kg": 470}, headers=auth).json()["weight_kg"] == 470
    assert client.delete(f"/api/animals/{aid}", headers=auth).status_code == 204
    assert client.get(f"/api/animals/{aid}", headers=auth).status_code == 404


@pytest.mark.parametrize("body", [
    {"tag_id": "12345", "name": "Short"},
    {"tag_id": "123456789012", "name": "X", "species": "goat"},
    {"tag_id": "123456789012", "name": "X", "weight_kg": 5000},
    {"tag_id": "123456789012", "name": "X", "date_of_birth": (TODAY + timedelta(days=5)).isoformat()},
])
def test_animal_validation(client, auth, body):
    assert client.post("/api/animals", json=body, headers=auth).status_code == 422


def test_milk_record_and_events(client, auth):
    aid = next(r["id"] for r in client.get("/api/animals", headers=auth).json() if r["name"] == "Lakshmi")
    r = client.post(f"/api/animals/{aid}/milk", json={"date": TODAY.isoformat(), "session": "evening", "litres": 4.5, "fat_pct": 4.4},
                    headers=auth)
    assert r.status_code == 201
    assert client.post(f"/api/animals/{aid}/milk", json={"date": TODAY.isoformat(), "session": "noon", "litres": 4}, headers=auth).status_code == 422
    assert client.post(f"/api/animals/{aid}/milk", json={"date": TODAY.isoformat(), "session": "morning", "litres": 99}, headers=auth).status_code == 422
    ev = client.post(f"/api/animals/{aid}/events", json={"type": "insemination", "date": TODAY.isoformat(), "method": "AI"}, headers=auth)
    assert ev.status_code == 201 and ev.json()["breeding"]["state"] == "inseminated"
    v = client.post(f"/api/animals/{aid}/events", json={"type": "vaccination", "date": TODAY.isoformat(), "vaccine_code": "FMD"}, headers=auth)
    assert v.status_code == 201
    bad = client.post(f"/api/animals/{aid}/events", json={"type": "vaccination", "date": TODAY.isoformat()}, headers=auth)
    assert bad.status_code == 422


# ------------------------------------------------------------------ chat + agent logs
def test_chat_round_trip_and_logs(client, auth):
    r = client.post("/api/chat", json={"text": "Gauri ne aaj subah 6 litre diya"}, headers=auth)
    assert r.status_code == 200 and r.json()["pending"] == "confirm"
    r2 = client.post("/api/chat", json={"text": "haan"}, headers=auth).json()
    assert "Saved:" in r2["reply"]
    hist = client.get("/api/chat/history", headers=auth).json()
    assert [m["role"] for m in hist[-4:]] == ["user", "assistant", "user", "assistant"]
    runs = client.get("/api/agent/runs", headers=auth).json()
    assert runs[0]["route"] == "confirm"
    detail = client.get(f"/api/agent/runs/{runs[1]['id']}", headers=auth).json()
    assert any(s.get("type") == "nlu" for s in detail["steps"])


def test_timestamps_are_sent_with_a_utc_offset(client, auth):
    """SQLite drops the offset; the API must still say UTC, or an IST browser shows times 5h30 early."""
    from datetime import UTC, datetime

    client.post("/api/chat", json={"text": "namaste"}, headers=auth)
    stamps = [m["created_at"] for m in client.get("/api/chat/history", headers=auth).json()]
    stamps += [r["created_at"] for r in client.get("/api/agent/runs", headers=auth).json()]
    assert stamps
    for s in stamps:
        parsed = datetime.fromisoformat(s)
        assert parsed.utcoffset() is not None and parsed.utcoffset().total_seconds() == 0, s
        assert abs((datetime.now(UTC) - parsed).total_seconds()) < 600, s


def test_chat_validation(client, auth):
    assert client.post("/api/chat", json={"text": ""}, headers=auth).status_code == 422
    assert client.post("/api/chat", json={"text": "x" * 1001}, headers=auth).status_code == 422


def test_other_farmer_cannot_read_runs(client, auth, other_auth):
    client.post("/api/chat", json={"text": "namaste"}, headers=auth)
    rid = client.get("/api/agent/runs", headers=auth).json()[0]["id"]
    assert client.get(f"/api/agent/runs/{rid}", headers=other_auth).status_code == 404


def test_voice_endpoint_reports_unavailable_stt(client, auth):
    r = client.post("/api/chat/voice", files={"audio": ("a.webm", b"\x1aE\xdf\xa3" + b"0" * 100, "audio/webm")}, headers=auth)
    assert r.status_code == 501


def test_image_endpoint_validates(client, auth):
    assert client.post("/api/chat/image", files={"image": ("x.txt", b"hello", "text/plain")}, headers=auth).status_code == 422
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    r = client.post("/api/chat/image", files={"image": ("x.png", png, "image/png")}, headers=auth)
    assert r.status_code == 200 and r.json()["available"] is False


# ------------------------------------------------------------------ dashboard / planner / money
def test_dashboard(client, auth):
    d = client.get("/api/dashboard", headers=auth).json()
    assert d["herd"]["total"] == 10
    assert d["milk"]["yesterday_litres"] > 0 and len(d["milk"]["trend"]) >= 28
    assert any(x["animal_name"] == "Gauri" for x in d["yield_drops"])
    assert d["weather"]["is_mock"] is True


def test_planner_endpoints(client, auth):
    v = client.get("/api/planner/vaccines", headers=auth).json()
    assert any(i["status"] == "overdue" and i["code"] == "FMD" for i in v["items"])
    b = client.get("/api/planner/breeding?days=90", headers=auth).json()
    kinds = {e["kind"] for e in b["calendar"]}
    assert {"heat", "calving"} <= kinds and b["constants"]["gestation_days"]["buffalo"] == 310


def test_ration_and_feed_prices(client, auth):
    feeds = client.get("/api/feeds", headers=auth).json()["feeds"]
    assert any(f["code"] == "cattle_feed" for f in feeds)
    r = client.put("/api/feeds", json={"items": [{"feed_code": "cattle_feed", "price_per_kg": 20, "available": True}]}, headers=auth)
    assert r.status_code == 200
    assert client.put("/api/feeds", json={"items": [{"feed_code": "unicorn_hay", "price_per_kg": 1}]}, headers=auth).status_code == 422
    plan = client.post("/api/ration", json={"weight_kg": 400, "milk_litres": 12}, headers=auth).json()
    assert plan["feasible"] and plan["daily_cost"] > 0
    assert client.post("/api/ration", json={"milk_litres": 100}, headers=auth).status_code == 422


def test_earnings_and_weather(client, auth):
    e = client.get("/api/earnings", headers=auth).json()
    assert e["totals"]["litres"] > 0
    assert client.get(f"/api/earnings?start={TODAY}&end={TODAY - timedelta(days=3)}", headers=auth).status_code == 422
    w = client.get("/api/weather", headers=auth).json()
    assert len(w["days"]) == 3 and "heat_stress" in w


def test_knowledge(client, auth):
    r = client.get("/api/knowledge/search?q=thanela&category=vet", headers=auth).json()
    assert r["results"] and "mastitis" in r["results"][0]["title"].lower()
    assert client.get("/api/knowledge/search?q=x&category=evil", headers=auth).status_code == 422
    docs = client.get("/api/knowledge/docs", headers=auth).json()
    assert len(docs["documents"]) >= 25


def test_reminders_and_alerts(client, auth):
    rems = client.get("/api/reminders", headers=auth).json()
    assert rems
    rid = rems[0]["id"]
    assert client.post(f"/api/reminders/{rid}/done", headers=auth).json()["status"] == "done"
    assert client.post(f"/api/reminders/{rid}/explode", headers=auth).status_code == 404
    client.post("/api/digest/run", headers=auth)
    alerts = client.get("/api/alerts", headers=auth).json()
    assert alerts
    assert client.post(f"/api/alerts/{alerts[0]['id']}/ack", headers=auth).json()["acknowledged"]


def test_settings(client, auth):
    r = client.put("/api/settings/profile", json={"language": "hi", "weather_scenario": "heatwave"}, headers=auth)
    assert r.json()["language"] == "hi"
    assert client.put("/api/settings/profile", json={"language": "fr"}, headers=auth).status_code == 422
    p = client.put("/api/settings/pricing", json={"milk_price_mode": "flat", "price_per_kg_fat": 400, "price_per_kg_snf": 250,
                                                   "flat_price_per_litre": 45}, headers=auth)
    assert p.json()["flat_price_per_litre"] == 45
    code = client.post("/api/settings/telegram-code", headers=auth).json()["code"]
    assert len(code) == 6
    w = client.get("/api/weather", headers=auth).json()
    assert w["heat_stress"]["level"] in ("moderate", "severe")


def test_status_graph_evals(client, auth):
    s = client.get("/api/system/status", headers=auth).json()
    assert s["llm"]["provider"] == "offline" and s["rag"]["chunks"] > 100
    g = client.get("/api/agent/graph", headers=auth).json()
    assert "supervisor" in g["turn"] and "yield_monitor" in g["digest"]
    assert client.get("/api/evals", headers=auth).status_code == 200


def test_security_headers_and_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp
    assert "content-security-policy" not in client.get("/api/docs").headers  # Swagger UI loads from a CDN


# ------------------------------------------------------------------ webhooks
def test_telegram_webhook_disabled_without_token(client):
    assert client.post("/api/telegram/webhook", json={}).status_code == 503


def test_whatsapp_verify(client):
    ok = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "test-wa-verify", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert bad.status_code == 403
