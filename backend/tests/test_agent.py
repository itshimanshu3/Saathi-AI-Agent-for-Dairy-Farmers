"""Agent workflow tests: confirmation (HITL), triage dialogue, emergencies, safety, digest, Groq loop."""

from __future__ import annotations

import copy
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.agent import digest, groq_brain
from app.agent.graph import run_turn
from app.models import AgentRun, Alert, ConversationState, HealthCase, MilkRecord, Reminder
from tests.conftest import TODAY


def say(db, farmer, text, mode="offline"):
    res = run_turn(db, farmer, text, mode=mode)
    db.commit()
    return res


def milk(db, a, session="morning", d=TODAY):
    return db.scalar(select(MilkRecord).where(MilkRecord.animal_id == a.id, MilkRecord.date == d, MilkRecord.session == session))


# ------------------------------------------------------------------ daily logging + HITL
def test_milk_log_requires_confirmation(db, farmer, animal):
    g, lk = animal("Gauri"), animal("Lakshmi")
    r = say(db, farmer, "Gauri ne aaj subah 6 litre diya aur Lakshmi ne 5")
    assert r["intent"] == "log_milk" and r["pending"] == "confirm"
    assert "Shall I save this?" in r["reply"]
    assert milk(db, g) is None, "nothing may be written before the farmer confirms"
    r2 = say(db, farmer, "haan")
    assert r2["route"] == "confirm" and "Saved:" in r2["reply"]
    assert milk(db, g).litres == 6.0 and milk(db, lk).litres == 5.0
    assert milk(db, g).source == "web"


def test_milk_log_cancelled(db, farmer, animal):
    say(db, farmer, "Gauri ne aaj subah 6 litre diya")
    r = say(db, farmer, "nahi")
    assert "did not save" in r["reply"].lower()
    assert milk(db, animal("Gauri")) is None
    assert db.scalar(select(ConversationState).where(ConversationState.farmer_id == farmer.id)) is None


def test_new_message_drops_unanswered_confirmation(db, farmer, animal):
    say(db, farmer, "Gauri ne aaj subah 6 litre diya")
    say(db, farmer, "Lakshmi ki agli garmi kab hai?")
    r = say(db, farmer, "haan")
    assert r["route"] != "confirm"
    assert milk(db, animal("Gauri")) is None


def test_hindi_reply_for_devanagari(db, farmer):
    r = say(db, farmer, "गौरी ने सुबह 6 लीटर दूध दिया")
    assert r["lang"] == "hi" and "सेव करूँ?" in r["reply"]


def test_vaccination_log_marks_reminder_done(db, farmer, animal):
    lk = animal("Lakshmi")
    rem = db.scalar(select(Reminder).where(Reminder.animal_id == lk.id, Reminder.dedupe_key.like(f"vacc:{lk.id}:FMD:%")))
    assert rem is not None and rem.status == "pending"
    say(db, farmer, "Lakshmi ko aaj FMD ka tika laga")
    say(db, farmer, "haan")
    db.refresh(rem)
    assert rem.status == "done"


def test_remember_note_long_term_memory(db, farmer, animal):
    say(db, farmer, "yaad rakhna ki Rani ko khal pasand hai")
    say(db, farmer, "haan")
    rani = animal("Rani")
    db.refresh(rani)
    assert "Rani ko khal pasand hai" in (rani.notes or "")


def test_bare_number_offers_to_log(db, farmer):
    r = say(db, farmer, "Bhuri 7")
    assert r["pending"] == "confirm" and "7.0" in r["reply"]


# ------------------------------------------------------------------ sick-cow triage
def test_triage_dialogue_creates_case_and_follow_up(db, farmer, animal):
    r1 = say(db, farmer, "Gauri chara nahi kha rahi")
    assert r1["pending"] == "triage" and "?" in r1["reply"]
    r2 = say(db, farmer, "haan")       # fever? yes
    r3 = say(db, farmer, "nahi")
    final = r3 if r3["pending"] is None else say(db, farmer, "2 din se")
    assert final["urgency"] in ("vet_24h", "emergency")
    assert "1962" in final["reply"] and "i am not a vet" in final["reply"].lower()
    case = db.scalar(select(HealthCase).where(HealthCase.animal_id == animal("Gauri").id).order_by(HealthCase.id.desc()))
    assert case is not None and "not_eating" in case.symptoms
    fu = db.scalar(select(Reminder).where(Reminder.dedupe_key == f"follow:{case.id}"))
    assert fu is not None and fu.due_date == TODAY + timedelta(days=1)
    assert r2["route"] == "triage_followup"


def test_unrecognised_complaint_gets_conservative_triage(db, farmer):
    r = say(db, farmer, "Gauri kuch theek nahi lag rahi, sust hai")
    assert r["route"] == "supervisor" and r["pending"] == "triage"
    for _ in range(3):
        if r["pending"] != "triage":
            break
        r = say(db, farmer, "pata nahi")
    assert r["urgency"] == "vet_24h"
    assert "1962" in r["reply"]


def test_new_complaint_with_nahi_does_not_answer_pending_confirm(db, farmer, animal):
    """Regression (found in E2E): "Bhuri chara nahi kha rahi" contains "nahi" but is a new complaint."""
    r1 = say(db, farmer, "Gauri ne aaj shaam 7.5 litre diya")
    assert r1["pending"] == "confirm"
    r2 = say(db, farmer, "Bhuri chara nahi kha rahi")
    assert r2["route"] == "supervisor" and r2["intent"] == "health_symptom"
    assert r2["pending"] == "triage"
    assert "was not saved" in r2["reply"]  # the farmer is told the milk record was not saved
    saved = db.scalars(select(MilkRecord).where(MilkRecord.animal_id == animal("Gauri").id, MilkRecord.litres == 7.5)).all()
    assert saved == []
    # a later "haan" now answers the triage question, not the dropped confirmation
    r3 = say(db, farmer, "haan")
    assert r3["route"] == "triage_followup"


def test_correction_replaces_pending_confirm(db, farmer):
    say(db, farmer, "Gauri ne aaj shaam 7 litre diya")
    r = say(db, farmer, "nahi, Gauri ne aaj shaam 8 litre diya")
    assert r["route"] == "supervisor" and r["pending"] == "confirm"
    assert "8.0" in r["reply"]


def test_emergency_skips_questions(db, farmer):
    r = say(db, farmer, "Bhuri gir gayi hai, uth nahi rahi")
    assert r["route"] == "emergency" and r["urgency"] == "emergency"
    assert "1962" in r["reply"] and r["pending"] is None


def test_medicine_request_refused_but_triaged(db, farmer):
    r = say(db, farmer, "Gauri ko bukhar hai, kaunsi dawai dun?")
    assert r["route"] == "medicine"
    assert "cannot tell you a medicine name or dose" in r["reply"]


def test_general_disease_question_is_knowledge_not_triage(db, farmer):
    r = say(db, farmer, "lumpy se kaise bachayein")
    assert r["intent"] == "vet_knowledge_query" and r["pending"] is None
    assert r["citations"], "knowledge answers must cite their source"


def test_every_turn_is_logged(db, farmer):
    say(db, farmer, "namaste")
    run = db.scalar(select(AgentRun).where(AgentRun.farmer_id == farmer.id).order_by(AgentRun.id.desc()))
    assert run.route == "supervisor" and run.intent == "greeting" and run.steps and run.latency_ms >= 0


# ------------------------------------------------------------------ morning digest
def test_digest_flags_drop_and_opens_triage(db, farmer):
    res = digest.run_digest(db, farmer, TODAY)
    db.commit()
    text = res["text"]
    assert "Gauri" in text and "udder swelling" in text
    assert "💉" in text  # FMD overdue for Lakshmi/Bhuri
    assert len(text.splitlines()) <= 9, "digest must stay one short message"
    assert db.scalar(select(Alert).where(Alert.farmer_id == farmer.id, Alert.kind == "yield_drop")) is not None
    st = db.scalar(select(ConversationState).where(ConversationState.farmer_id == farmer.id, ConversationState.kind == "triage"))
    assert st is not None and st.payload["last_question"] == "q_udder"
    # the farmer answers the digest's question
    r = say(db, farmer, "haan")
    assert r["route"] == "triage_followup"
    # idempotent per day
    assert digest.run_digest(db, farmer, TODAY)["skipped"] is True


def test_quiet_digest_for_other_farmer(db, other_farmer):
    res = digest.run_digest(db, other_farmer, TODAY)
    assert res["text"].startswith("🌅")


def test_run_all_isolated_per_farmer(fresh_db):
    from app.db import SessionLocal

    out = digest.run_all(SessionLocal, TODAY)
    assert len(out) == 2 and all(not r.get("error") for r in out)


# ------------------------------------------------------------------ Groq supervisor (fake client, no network)
def _resp(content=None, *calls, finish=None, model="openai/gpt-oss-120b"):
    """One Chat Completions response, shaped like Groq's (OpenAI-compatible) JSON."""
    msg = {"role": "assistant", "content": content}
    if calls:
        msg["tool_calls"] = list(calls)
    return {"model": model, "choices": [{"index": 0, "message": msg, "finish_reason": finish or ("tool_calls" if calls else "stop")}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


def _call(name, args, id_="call_1"):
    return {"id": id_, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def chat(self, payload):
        self.calls.append(copy.deepcopy(payload))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def fake_groq():
    def install(script):
        c = FakeClient(script)
        groq_brain.set_client(c)
        return c

    yield install
    groq_brain.set_client(None)


def test_groq_loop_tool_use_then_confirm(db, farmer, animal, fake_groq):
    c = fake_groq([
        _resp(None, _call("propose_records", {"records": [{"type": "milk", "animal": "Gauri", "session": "morning", "litres": 6.5}]})),
        _resp("Gauri — today (morning): 6.5 L. Shall I save this? (yes / no)"),
    ])
    r = say(db, farmer, "Gauri ne subah saadhe chhe litre diya", mode="groq")
    assert r["mode"] == "groq" and r["pending"] == "confirm"
    first = c.calls[0]
    assert first["model"] == "openai/gpt-oss-120b" and first["reasoning_effort"] == "medium"
    assert first["messages"][0]["role"] == "system" and first["tool_choice"] == "auto"
    assert {t["function"]["name"] for t in first["tools"]} >= {"propose_records", "assess_health", "search_knowledge"}
    # the assistant's tool call is replayed, then the tool result with the matching id
    assistant, result = c.calls[1]["messages"][-2], c.calls[1]["messages"][-1]
    assert assistant["role"] == "assistant" and assistant["tool_calls"][0]["id"] == "call_1"
    assert result["role"] == "tool" and result["tool_call_id"] == "call_1" and not result["content"].startswith("ERROR")
    assert milk(db, animal("Gauri")) is None
    say(db, farmer, "haan")
    assert milk(db, animal("Gauri")).litres == 6.5


def test_groq_tool_error_is_reported_back(db, farmer, fake_groq):
    c = fake_groq([
        _resp(None, _call("get_animal", {"name": "Nonexistent"})),
        _resp("I could not find that animal."),
    ])
    say(db, farmer, "Nonexistent ka haal", mode="groq")
    res = c.calls[1]["messages"][-1]
    assert res["content"].startswith("ERROR") and "Animal not found" in res["content"]


def test_groq_bad_tool_arguments_are_reported_back(db, farmer, fake_groq):
    bad = {"id": "call_x", "type": "function", "function": {"name": "get_animal", "arguments": "{not json"}}
    c = fake_groq([_resp(None, bad), _resp("Sorry, please try again.")])
    r = say(db, farmer, "Gauri ka haal", mode="groq")
    assert r["mode"] == "groq" and "not valid JSON" in c.calls[1]["messages"][-1]["content"]


def test_groq_output_guard_redacts_drugs_and_forces_1962(db, farmer, fake_groq):
    fake_groq([
        _resp(None, _call("assess_health", {"symptoms": ["bloat"], "animal_name": "Gauri", "finalize": True})),
        _resp("Gauri ka pet phoola hai. Turpentine 50 ml pila dein. Chalate rahein."),
    ])
    r = say(db, farmer, "Gauri ka pet bahut phool gaya hai", mode="groq")
    assert "turpentine" not in r["reply"].lower() and "50 ml" not in r["reply"]
    assert "1962" in r["reply"]
    assert r["urgency"] == "emergency"


def test_groq_network_error_falls_back_offline(db, farmer, fake_groq):
    fake_groq([httpx.ConnectError("no network")])
    r = say(db, farmer, "Lakshmi ki agli garmi kab hai?", mode="groq")
    assert r["mode"] == "offline_fallback" and "Lakshmi" in r["reply"]


@pytest.mark.parametrize("status", [400, 401, 429, 503])
def test_groq_http_errors_fall_back(db, farmer, status):
    """Real client against a fake network: bad key, quota used up, bad tool call, outage -> offline brain answers."""
    def handler(request):
        assert request.url.path == "/openai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        return httpx.Response(status, json={"error": {"message": "nope", "code": "test_error"}})

    groq_brain.set_client(groq_brain.GroqHTTP("test-key", "https://api.groq.com/openai/v1", transport=httpx.MockTransport(handler)))
    try:
        r = say(db, farmer, "namaste", mode="groq")
    finally:
        groq_brain.set_client(None)
    assert r["mode"] == "offline_fallback" and r["reply"]
    run = db.scalars(select(AgentRun).order_by(AgentRun.id.desc())).first()
    assert any(st.get("type") == "fallback_offline" and str(status) in st.get("reason", "") for st in run.steps)


def test_groq_real_client_parses_a_reply(db, farmer):
    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == "openai/gpt-oss-120b"
        return httpx.Response(200, json=_resp("Hello! How is your herd today?"))

    groq_brain.set_client(groq_brain.GroqHTTP("test-key", "https://api.groq.com/openai/v1", transport=httpx.MockTransport(handler)))
    try:
        r = say(db, farmer, "namaste", mode="groq")
    finally:
        groq_brain.set_client(None)
    assert r["mode"] == "groq" and "How is your herd" in r["reply"]


def _rate_limited(wait_text, headers=None):
    return httpx.Response(429, headers=headers or {}, json={"error": {"code": "rate_limit_exceeded",
                          "message": f"Rate limit reached on tokens per minute (TPM). Please try again in {wait_text}."}})


def test_groq_short_rate_limit_waits_and_retries(db, farmer):
    answers = [_rate_limited("1.5075s"), _rate_limited("", {"retry-after": "2"}), httpx.Response(200, json=_resp("Hello!"))]
    waits = []
    client = groq_brain.GroqHTTP("k", "https://api.groq.com/openai/v1", transport=httpx.MockTransport(lambda req: answers.pop(0)),
                                 sleep=waits.append)
    groq_brain.set_client(client)
    try:
        r = say(db, farmer, "namaste", mode="groq")
    finally:
        groq_brain.set_client(None)
    assert r["mode"] == "groq" and "Hello!" in r["reply"]
    assert [round(w, 2) for w in waits] == [1.76, 2.25]


def test_groq_daily_limit_does_not_wait(db, farmer):
    calls, waits = [], []

    def handler(req):
        calls.append(req)
        return _rate_limited("7m12.5s")  # tokens per day used up

    groq_brain.set_client(groq_brain.GroqHTTP("k", "https://api.groq.com/openai/v1", transport=httpx.MockTransport(handler), sleep=waits.append))
    try:
        r = say(db, farmer, "namaste", mode="groq")
    finally:
        groq_brain.set_client(None)
    assert r["mode"] == "offline_fallback" and len(calls) == 1 and waits == []


def test_groq_without_key_falls_back(db, farmer, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "groq_api_key", None)
    r = say(db, farmer, "namaste", mode="groq")
    assert r["mode"] == "offline_fallback" and r["reply"]


def test_groq_content_filter_handled(db, farmer, fake_groq):
    fake_groq([_resp("", finish="content_filter")])
    r = say(db, farmer, "namaste", mode="groq")
    assert r["reply"] and r["mode"] == "offline_fallback"


def test_groq_round_limit(db, farmer, fake_groq):
    fake_groq([_resp(None, _call("list_animals", {}, f"t{i}")) for i in range(10)])
    r = say(db, farmer, "sab pashu dikhao", mode="groq")
    assert r["mode"] == "offline_fallback" and r["reply"]


def test_provider_choice():
    from app.config import Settings

    assert Settings(llm_provider="auto", groq_api_key=None).resolved_llm_provider() == "offline"
    assert Settings(llm_provider="auto", groq_api_key="k").resolved_llm_provider() == "groq"
    assert Settings(llm_provider="offline", groq_api_key="k").resolved_llm_provider() == "offline"
    assert Settings(llm_provider="groq").resolved_llm_provider() == "groq"
    # an old .env that still says "anthropic" behaves like auto
    assert Settings(llm_provider="anthropic", groq_api_key=None).resolved_llm_provider() == "offline"


def test_emergency_path_never_calls_model(db, farmer, fake_groq):
    c = fake_groq([])
    r = say(db, farmer, "Gauri ko saans lene mein bahut dikkat hai, gir gayi", mode="groq")
    assert r["route"] == "emergency" and c.calls == []
