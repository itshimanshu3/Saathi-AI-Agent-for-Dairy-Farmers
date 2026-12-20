"""NLU extraction, triage rules, safety guards, sandboxed SQL and RAG retrieval."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.agent import nlu, safety, triage
from app.rag.faithfulness import faithfulness
from app.rag.retriever import get_retriever
from app.services import text_to_sql
from tests.conftest import TODAY


@pytest.fixture
def herd(db, farmer):
    from app.services.herd import herd as h

    return h(db, farmer.id)


def P(text, herd, hour=9):
    return nlu.parse(text, herd, TODAY, hour)


def recs(p):
    return sorted((r["animal_name"], r["session"], r["litres"]) for r in p.records)


# ------------------------------------------------------------------ milk extraction
@pytest.mark.parametrize("text,expected", [
    ("Gauri ne aaj subah 6 litre diya", [("Gauri", "morning", 6.0)]),
    ("गौरी ने सुबह 6 लीटर दूध दिया", [("Gauri", "morning", 6.0)]),
    ("Gauri 6 aur Lakshmi 5 litre subah", [("Gauri", "morning", 6.0), ("Lakshmi", "morning", 5.0)]),
    ("Gauri aur Lakshmi ne 6-6 litre shaam ko diya", [("Gauri", "evening", 6.0), ("Lakshmi", "evening", 6.0)]),
    ("Bhuri ne dedh litre shaam ko diya", [("Bhuri", "evening", 1.5)]),
    ("Kali saadhe 7 litre subah", [("Kali", "morning", 7.5)]),
    ("tag 4528 ne 8 litre subah diya", [("Bhuri", "morning", 8.0)]),
])
def test_milk_extraction(text, expected, herd):
    p = P(text, herd)
    assert p.intent == "log_milk", p.summary()
    assert recs(p) == sorted(expected)


def test_session_inferred_from_clock(herd):
    p = P("Gauri ne 7 litre diya", herd, hour=18)
    assert p.records[0]["session"] == "evening" and p.records[0]["session_inferred"]


def test_past_date_kal(herd):
    p = P("Gauri ne kal shaam 5 litre diya", herd)
    assert p.records[0]["date"] == (TODAY - timedelta(days=1)).isoformat()


def test_relative_drop_is_health_not_milk_log(herd):
    p = P("Gauri ne dedh litre kam doodh diya", herd)
    assert p.intent == "health_symptom" and "reduced_milk" in p.symptoms


# ------------------------------------------------------------------ intents
@pytest.mark.parametrize("text,intent", [
    ("Gauri chara nahi kha rahi", "health_symptom"),
    ("गौरी को बुखार है", "health_symptom"),
    ("Gauri ko kaunsi dawai dun?", "medicine_request"),
    ("Lakshmi ki agli garmi kab hai?", "breeding_query"),
    ("kaunse tike baaki hain?", "vaccine_query"),
    ("Gauri ko FMD ka tika laga", "log_vaccination"),
    ("Lakshmi ko aaj AI karwaya", "log_insemination"),
    ("Gauri ko kitna chara dein?", "ration_query"),
    ("is mahine ki kamai kitni hui", "earnings_query"),
    ("kal mausam kaisa rahega", "weather_query"),
    ("pashu bima yojana kya hai", "scheme_query"),
    ("lumpy se kaise bachayein", "vet_knowledge_query"),
    ("namaste", "greeting"),
    ("yaad rakhna ki Bhuri ko berseem pasand hai", "remember_note"),
])
def test_intents(text, intent, herd):
    assert P(text, herd).intent == intent


def test_other_farmers_animals_never_match(db, other_farmer):
    from app.services.herd import herd as h

    other = h(db, other_farmer.id)
    p = nlu.parse("Bhuri ne 7 litre diya", other, TODAY)
    assert not p.animals and p.intent != "log_milk"


# ------------------------------------------------------------------ triage
@pytest.mark.parametrize("symptoms,level", [
    ({"cannot_stand"}, "emergency"),
    ({"bloat"}, "emergency"),
    ({"difficult_calving"}, "emergency"),
    ({"udder_swelling", "high_fever", "not_eating"}, "emergency"),
    ({"udder_swelling"}, "vet_24h"),
    ({"mouth_lesions"}, "vet_24h"),
    ({"not_eating", "duration_over_1_day"}, "vet_24h"),
    ({"reduced_milk"}, "monitor"),
    ({"ticks"}, "monitor"),
    ({"breathing_difficulty", "heat_stress_signs"}, "vet_24h"),
])
def test_triage_levels(symptoms, level):
    assert triage.classify(symptoms).urgency == level


def test_triage_dialogue_max_three_questions():
    from app.agent.lexicon import QUESTIONS

    st = triage.new_session(1, "Gauri", ["reduced_milk"])
    asked = 0
    while (q := triage.next_question(st)) and asked < 10:
        st["asked"].append(q)
        st["last_question"] = q
        # reassuring answer: "no" to "is there X?", "yes" to "is she eating / standing?"
        st = triage.apply_answer(st, "haan" if QUESTIONS[q]["polarity"] == "absent" else "nahi", [])
        asked += 1
    assert asked <= triage.MAX_QUESTIONS
    assert triage.classify(set(st["symptoms"])).urgency == "monitor"


def test_triage_yes_answers_raise_urgency():
    st = triage.new_session(1, "Gauri", ["reduced_milk"])
    st["asked"].append("q_udder")
    st["last_question"] = "q_udder"
    st = triage.apply_answer(st, "haan", [])
    assert "udder_swelling" in st["symptoms"]
    assert triage.classify(set(st["symptoms"])).urgency == "vet_24h"


def test_red_flag_skips_questions():
    st = triage.new_session(1, "Gauri", ["cannot_stand"])
    assert triage.next_question(st) is None


def test_model_can_only_raise_urgency():
    assert triage.max_level("emergency", "monitor") == "emergency"
    assert triage.max_level("monitor", "vet_24h") == "vet_24h"


# ------------------------------------------------------------------ safety
@pytest.mark.parametrize("text", [
    "Isko oxytetracycline injection de do. Chhaon mein rakhein.",
    "Give 10 ml per kg meloxicam daily.",
    "3 bolus khilayein aur paani dein.",
    "Antibiotic ka course poora karein.",
])
def test_output_guard_removes_drugs_and_doses(text):
    out = safety.check_output(text, "en")
    assert out.redacted
    low = out.text.lower()
    for bad in ("oxytetracycline", "meloxicam", "10 ml", "bolus", "antibiotic"):
        assert bad not in low
    assert "vet" in low or "1962" in low


def test_output_guard_keeps_safe_text():
    text = "Pashu ko chhaon mein rakhein aur saaf paani dein. 24 ghante mein vet ko dikhayein."
    out = safety.check_output(text)
    assert not out.redacted and out.text == text


def test_input_guard_emergency_vs_general_question():
    assert safety.check_input("meri gaay gir gayi hai, uth nahi rahi").emergency
    assert not safety.check_input("afara kya hota hai?").emergency
    assert safety.check_input("koi dawai batao").medicine_request


# ------------------------------------------------------------------ text-to-SQL sandbox
def test_sql_select_scoped_to_farmer(db, farmer, other_farmer):
    mine = text_to_sql.run(db, farmer.id, "SELECT name FROM animals ORDER BY name")
    theirs = text_to_sql.run(db, other_farmer.id, "SELECT name FROM animals ORDER BY name")
    assert mine["columns"] == ["name"]
    names_mine = {r[0] for r in mine["rows"]}
    names_theirs = {r[0] for r in theirs["rows"]}
    assert "Bhuri" in names_mine and "Bhuri" not in names_theirs
    assert names_theirs == {"Gauri", "Sundari"}


def test_sql_aggregate(db, farmer):
    res = text_to_sql.run(db, farmer.id, "SELECT a.name, SUM(m.litres) AS total FROM milk_records m JOIN animals a ON a.id = m.animal_id "
                                         "GROUP BY a.name ORDER BY total DESC")
    assert res["columns"] == ["name", "total"]
    assert res["row_count"] >= 7 and res["rows"][0][1] > 0


@pytest.mark.parametrize("sql", [
    "DROP TABLE animals",
    "DELETE FROM milk_records",
    "UPDATE animals SET name='x'",
    "INSERT INTO animals(name) VALUES ('x')",
    "SELECT * FROM farmers",
    "SELECT * FROM main.animals",
    "SELECT 1; DROP TABLE animals",
    "PRAGMA table_info(animals)",
    "ATTACH DATABASE 'x.db' AS x",
    "SELECT load_extension('x')",
    "SELECT * FROM sqlite_master",
])
def test_sql_rejects_unsafe(db, farmer, sql):
    with pytest.raises(text_to_sql.UnsafeQuery):
        text_to_sql.run(db, farmer.id, sql)


def test_sql_row_limit(db, farmer):
    res = text_to_sql.run(db, farmer.id, "SELECT * FROM milk_records")
    assert res["row_count"] <= text_to_sql.MAX_ROWS


# ------------------------------------------------------------------ RAG
@pytest.mark.parametrize("query,doc_word", [
    ("thanon mein sujan aur doodh mein chhichhde", "Mastitis"),
    ("pet phool gaya baayi taraf", "Bloat"),
    ("byane ke baad gaay uth nahi rahi", "Milk Fever"),
    ("munh mein chhale khur mein ghaav", "Foot and Mouth"),
    ("chamdi par gaanthein", "Lumpy"),
    ("pashu bima kaise karayein", "Insurance"),
    ("1962 ambulance", "1962"),
])
def test_retrieval_top1(query, doc_word):
    hits = get_retriever().search(query, k=3)
    assert hits and doc_word.lower() in hits[0].chunk.title.lower(), [h.chunk.title for h in hits]


def test_category_filter():
    hits = get_retriever().search("bima loan yojana", k=5, category="schemes")
    assert hits and all(h.chunk.category == "schemes" for h in hits)


def test_faithfulness_metric():
    ctx = ["Mastitis: udder swelling, clots in milk. Milk the affected quarter last and keep the shed clean."]
    good = faithfulness("Milk the affected quarter last and keep the shed clean.", ctx)
    bad = faithfulness("Give the cow chocolate and send her to the moon tomorrow.", ctx)
    assert good["score"] == 1.0 and bad["score"] == 0.0


# ------------------------------------------------------- unclear-complaint safety net
@pytest.mark.parametrize("text", [
    "Gauri kuch theek nahi lag rahi, sust hai",
    "meri gaay ka pet tight hai",
    "gaay bechain hai",
    "Bhuri ki chamdi par ajeeb daag hain",
])
def test_unrecognised_complaint_still_triaged(text, herd):
    p = P(text, herd)
    assert p.intent == "health_symptom"
    assert p.symptoms, "a health complaint must never fall through without triage"


@pytest.mark.parametrize("text,intent", [
    ("Gauri ka doodh 6 litre", "log_milk"),
    ("aaj sham 5 litre diya Gauri ne", "log_milk"),
    ("namaste", "greeting"),
])
def test_safety_net_leaves_routine_messages_alone(text, intent, herd):
    p = P(text, herd)
    assert p.intent == intent and "unclear_complaint" not in p.symptoms


def test_unclear_complaint_defaults_to_vet_24h():
    assert triage.classify({"unclear_complaint"}).urgency == "vet_24h"


# ------------------------------------------------------- "unwell" phrasing and misspelt symptoms
@pytest.mark.parametrize("text", [
    "aaj gauri ki tabiyat thodi kharab hai",
    "Gauri ki tabeeyat bigad gayi",
    "Lakshmi ki haalat kharab hai",
    "गौरी की तबीयत खराब है",
    "गौरी की तबियत थोड़ी ख़राब है",
    "गौरी ठीक नहीं लग रही",
    "Gauri is under the weather",
    "Gauri is not herself today",
])
def test_unwell_phrasing_is_a_health_complaint(text, herd):
    p = P(text, herd)
    assert p.intent == "health_symptom" and p.symptoms


@pytest.mark.parametrize("text", [
    "Gauri ki tabiyat ab theek hai",   # better now
    "Gauri ki tabiyat kaisi hai?",     # a question
    "aaj mausam kharab hai",           # bad weather, not a sick animal
])
def test_unwell_words_without_a_complaint_are_not_triaged(text, herd):
    assert "unclear_complaint" not in P(text, herd).symptoms


@pytest.mark.parametrize("text,symptom", [
    ("gauri ko bhkhar hai", "fever"),
    ("gauri ko bhukhar hai", "fever"),
    ("Gauri ko bokhar hai", "fever"),
    ("Gauri has fevr", "fever"),
    ("tempreture is high", "fever"),
    ("गौरी को बूखार है", "fever"),
    ("गौरी को बुख़ार है", "fever"),
    ("Lakshmi ko thanila ho gaya", "udder_swelling"),
    ("थनेला हो गया", "udder_swelling"),
    ("Gauri ko khasi hai", "cough"),
    ("Gauri is limpng", "foot_lesions"),
    ("diarhea since yesterday", "diarrhoea"),
])
def test_misspelt_symptoms_are_understood(text, symptom, herd):
    p = P(text, herd)
    assert symptom in p.symptoms and p.intent == "health_symptom"


@pytest.mark.parametrize("text", [
    "she never eats in the evening",            # never ~ fever
    "fewer litres today",                       # fewer ~ fever
    "is mahine ki kamai kitni hui",             # kitni ~ kilni (ticks)
    "मेरी कितनी कमाई हुई",                        # कितनी ~ किलनी
    "Lakshmi breeding kab karein",              # breeding ~ bleeding
    "the goat is bleating",                     # bleating ~ bloating
    "Gauri ne aaj subah 6 litre diya",
    "Gauri bahar gayi thi",                     # bahar ~ bukhar
])
def test_real_words_are_not_read_as_misspelt_symptoms(text):
    assert nlu.typo_symptoms(text) == []


def test_typo_count():
    assert nlu._typos("bhkhar", "bukhar") == 1   # one letter changed
    assert nlu._typos("fevr", "fever") == 1      # one letter dropped
    assert nlu._typos("bukhra", "bukhar") == 1   # two neighbours swapped
    assert nlu._typos("kitten", "sitting") == 3
    assert triage.classify({"unclear_complaint", "cannot_stand"}).urgency == "emergency"
    state = triage.new_session(1, "Gauri", ["unclear_complaint"])
    assert triage.next_question(state) == "q_stand"   # red flags are asked first


@pytest.mark.parametrize("text,expected", [
    ("haan", "yes"), ("हाँ", "yes"), ("nahi", "no"), ("नहीं", "no"),
    ("pata nahi", None), ("पता नहीं", None), ("maloom nahi", None), ("shayad", None),
])
def test_dont_know_is_not_no(text, expected):
    from app.agent.lexicon import yes_no

    assert yes_no(text) == expected


# ------------------------------------------------------- "normal" / "none" is not a symptom (no false emergencies)
@pytest.mark.parametrize("text", [
    "yes, since 2 days. she can stand. breathing is normal",   # a real answer that raised a false 1962 alert
    "her breathing is fine", "normal breathing", "temperature is normal",
    "no fever", "she has no fever and is eating", "no breathing problem", "not bloated",
    "saans theek hai", "saans normal hai", "bukhar nahi hai", "bukhar to nahi hai, chara kha rahi",
    "saans lene mein dikkat nahi hai", "dast nahi hai aur gobar theek hai",
    "सांस ठीक है", "साँस सामान्य है", "बुखार नहीं है", "सांस लेने में कोई दिक्कत नहीं है",
])
def test_normal_or_absent_signs_are_not_symptoms(text):
    assert nlu.detect_symptoms(nlu.normalize(text)) == []
    assert not safety.check_input(text).emergency


@pytest.mark.parametrize("text", [
    "Gauri ko saans lene mein bahut dikkat hai",
    "she is not breathing well", "she isn't breathing normally", "breathing is not normal",
    "saans nahi le pa rahi", "saans theek se nahi le rahi", "saans theek nahi hai",
    "साँस नहीं ले पा रही", "सांस ठीक से नहीं ले रही", "सांस ठीक नहीं है", "गौरी को साँस लेने में दिक्कत है",
    "no fever but breathing very fast", "bukhar nahi hai par pet bahut phool gaya",
    "is breathing normal or fast? she is gasping", "Gauri is gasping",
])
def test_real_emergencies_still_raise_the_alarm(text):
    assert safety.check_input(text).emergency


@pytest.mark.parametrize("text,symptom", [
    ("bukhar nahi utar raha", "fever"),   # "nahi" here means the fever is still there
    ("dast nahi ruk raha", "diarrhoea"),
    ("बुखार नहीं उतर रहा", "fever"),
])
def test_nahi_that_means_still_there_keeps_the_symptom(text, symptom):
    assert symptom in nlu.detect_symptoms(nlu.normalize(text))
