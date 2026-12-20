"""English / Hindi: the farmer's language choice drives every reply, reminder, alert and digest."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select

from app.agent import digest, nlu
from app.agent import responses as R
from app.agent.graph import run_turn
from app.api.farm import _alert_message
from app.models import Alert
from app.services import herd as herd_svc
from app.services import reminders
from tests.conftest import TODAY

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def say(db, farmer, text):
    res = run_turn(db, farmer, text, mode="offline")
    db.commit()
    return res


@pytest.mark.parametrize(("text", "intent"), [
    ("Gauri gave 6 litres this morning", "log_milk"),
    ("Gauri gave six litres in the evening", "log_milk"),
    ("Gauri is not eating since yesterday", "health_symptom"),
    ("Kali's udder is swollen and hard", "health_symptom"),
    ("Nandini is giving less milk", "health_symptom"),
    ("Gauri can't get up", "health_symptom"),
    ("my cow is sick", "health_symptom"),
    ("When is Lakshmi's next heat?", "breeding_query"),
    ("When will Kamdhenu calve?", "breeding_query"),
    ("Which vaccines are due?", "vaccine_query"),
    ("How much feed for Gauri?", "ration_query"),
    ("How much did I earn this month?", "earnings_query"),
    ("Is there heat stress today?", "weather_query"),
    ("How do I get a loan for buying cows?", "scheme_query"),
    ("How to prevent FMD?", "vet_knowledge_query"),
    ("How much milk this week?", "milk_query"),
    ("Show all my animals", "herd_overview"),
    ("Tell me about Gauri", "animal_info"),
    ("What can you do?", "help"),
    ("Good evening", "greeting"),
    ("Lakshmi is in heat", "log_heat"),
    ("Gauri got AI today", "log_insemination"),
    ("Kamdhenu is pregnant", "log_pregnancy"),
    ("Kali is not pregnant", "log_pregnancy"),
    ("Gauri gave birth to a calf", "log_calving"),
    ("Gauri got the FMD vaccine today", "log_vaccination"),
    ("All animals were dewormed today", "log_vaccination"),
    ("Remember that Bhuri likes green fodder", "remember_note"),
    ("Can I give antibiotics to Gauri?", "medicine_request"),
    ("What medicine for mastitis?", "medicine_request"),
])
def test_english_messages_are_understood(db, farmer, text, intent):
    assert nlu.parse(text, herd_svc.herd(db, farmer.id), TODAY).intent == intent


def test_english_durations(db, farmer):
    animals = herd_svc.herd(db, farmer.id)
    assert "duration_over_1_day" in nlu.parse("Gauri has not eaten for 3 days", animals, TODAY).symptoms
    assert "not_eating_short" in nlu.parse("Gauri is not eating since this morning", animals, TODAY).symptoms


def test_english_farmer_gets_english_even_for_hinglish_input(db, farmer):
    assert farmer.language == "en"
    r = say(db, farmer, "Gauri ne aaj subah 6 litre diya")
    assert r["lang"] == "en" and "Shall I save this?" in r["reply"] and not DEVANAGARI.search(r["reply"])
    assert "Saved:" in say(db, farmer, "yes")["reply"]


def test_hindi_farmer_gets_hindi_even_for_english_input(db, farmer):
    farmer.language = "hi"
    db.commit()
    r = say(db, farmer, "Gauri gave 6 litres this morning")
    assert r["lang"] == "hi" and "सेव करूँ?" in r["reply"]
    assert "सेव हो गया" in say(db, farmer, "हाँ")["reply"]


def test_triage_questions_and_advice_in_both_languages(db, farmer):
    r = say(db, farmer, "Gauri is not eating")
    assert r["pending"] == "triage" and "fever" in r["reply"] and not DEVANAGARI.search(r["reply"])
    farmer.language = "hi"  # switching language mid-dialogue: the next question comes in Hindi
    db.commit()
    r = say(db, farmer, "नहीं")
    assert r["pending"] == "triage" and DEVANAGARI.search(r["reply"])


def test_knowledge_answer_follows_language(db, farmer):
    en = say(db, farmer, "What is mastitis?")["reply"]
    assert "udder" in en and "What to do now" in en
    farmer.language = "hi"
    db.commit()
    hi = say(db, farmer, "What is mastitis?")["reply"]
    assert "थन" in hi and "अभी क्या करें" in hi


def test_old_language_value_means_english(db, farmer):
    farmer.language = "hinglish"  # stored before this change
    db.commit()
    assert say(db, farmer, "help")["lang"] == "en"
    assert R.norm("hinglish") == "en" and R.norm(None) == "en" and R.norm("hi") == "hi"


def test_every_template_has_both_languages():
    for key, pair in R.T.items():
        en, hi = pair
        assert en and hi, key
        assert not DEVANAGARI.search(en), f"{key}: English text contains Hindi letters"
        assert set(re.findall(r"{(\w+)}", en)) == set(re.findall(r"{(\w+)}", hi)), f"{key}: placeholders differ"


def test_digest_in_each_language(db, farmer):
    en = digest.run_digest(db, farmer, TODAY)["text"]
    assert "Good morning" in en and "udder swelling" in en
    alert = db.scalar(select(Alert).where(Alert.farmer_id == farmer.id, Alert.kind == "yield_drop"))
    assert "Gauri" in _alert_message(alert, "en") and "दूध" in _alert_message(alert, "hi")


def test_hindi_digest(db, farmer):
    farmer.language = "hi"
    db.commit()
    text = digest.run_digest(db, farmer, TODAY)["text"]
    assert "सुप्रभात" in text and "Good morning" not in text


def test_reminder_titles_follow_a_language_switch(db, farmer):
    reminders.refresh(db, farmer.id, TODAY)
    db.commit()
    animals = {a.id: a for a in herd_svc.herd(db, farmer.id, include_inactive=True)}
    rems = [r for r in reminders.pending(db, farmer.id, TODAY, horizon_days=60) if r.created_by != "farmer"]
    assert rems
    for r in rems:
        en, hi = reminders.to_dict(r, animals, "en"), reminders.to_dict(r, animals, "hi")
        assert not DEVANAGARI.search(en["title"]), en["title"]
        assert DEVANAGARI.search(hi["title"]), hi["title"]


def test_api_follows_profile_language(client, auth):
    def titles():
        return [r["title"] for r in client.get("/api/reminders", headers=auth).json()]

    me = client.get("/api/auth/me", headers=auth).json()
    assert me["language"] == "en"
    before = titles()
    assert before and not any(DEVANAGARI.search(t) for t in before)
    assert client.put("/api/settings/profile", json={"language": "hi"}, headers=auth).json()["language"] == "hi"
    after = titles()
    assert len(after) == len(before) and all(DEVANAGARI.search(t) for t in after)
    assert client.put("/api/settings/profile", json={"language": "hinglish"}, headers=auth).status_code == 422


def test_vaccine_plan_has_hindi_names(client, auth):
    items = client.get("/api/planner/vaccines", headers=auth).json()["items"]
    assert items and all(it["name_hi"] and "note_hi" in it for it in items)


@pytest.mark.parametrize("text", ["aaj gauri ki tabiyat thodi kharab hai", "gauri ko bhkhar hai", "गौरी की तबीयत खराब है"])
def test_messages_once_not_understood_now_start_triage(db, farmer, text):
    # these real messages used to get "Sorry, I did not understand"
    r = say(db, farmer, text)
    assert r["pending"] == "triage" and "did not understand" not in r["reply"]
