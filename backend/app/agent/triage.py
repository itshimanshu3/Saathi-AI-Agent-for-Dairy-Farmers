"""Rule-based health triage: follow-up questions and urgency classification.

Urgency levels (from the project overview):
* ``emergency`` - call the 1962 helpline / a vet now.
* ``vet_24h``   - get the animal seen by a vet within 24 hours.
* ``monitor``   - safe to watch at home; escalate if it gets worse.

The engine is deterministic. In LLM (Groq) mode the model may *raise* the urgency but never
lower it below this engine's result.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.agent import lexicon as L

LEVELS = ["monitor", "vet_24h", "emergency"]

# (reason key, predicate over the symptom set)
Rule = Callable[[set[str]], object]

EMERGENCY_RULES: list[tuple[str, Rule]] = [
    ("down_animal", lambda s: "cannot_stand" in s),
    ("difficult_calving", lambda s: "difficult_calving" in s),
    ("heavy_bleeding", lambda s: "heavy_bleeding" in s),
    ("convulsions", lambda s: "convulsions" in s),
    ("poisoning", lambda s: "poisoning" in s),
    ("prolapse", lambda s: "prolapse" in s),
    ("bloat", lambda s: "bloat" in s),
    ("breathing", lambda s: "breathing_difficulty" in s and "heat_stress_signs" not in s),
    ("hs_suspected", lambda s: "throat_swelling" in s and ({"fever", "high_fever", "breathing_difficulty"} & s)),
    ("high_fever_sick", lambda s: "high_fever" in s and ({"not_eating", "cannot_stand", "breathing_difficulty"} & s)),
    ("toxic_mastitis", lambda s: ({"udder_swelling", "blood_in_milk", "milk_clots"} & s) and {"high_fever", "not_eating"} <= s),
    ("calf_critical", lambda s: "calf_weak" in s and ({"diarrhoea", "dehydration"} & s)),
    ("dehydrated_diarrhoea", lambda s: "diarrhoea" in s and "dehydration" in s),
]

VET_24H_SYMPTOMS = {
    "fever", "high_fever", "udder_swelling", "milk_clots", "blood_in_milk", "mouth_lesions", "foot_lesions",
    "skin_nodules", "retained_placenta", "blood_in_dung", "abortion", "throat_swelling", "calf_weak", "dehydration",
    "unclear_complaint",  # could not understand the problem: be conservative and get a vet to look
}
VET_24H_RULES: list[tuple[str, Rule]] = [
    ("not_eating_long", lambda s: "not_eating" in s and "not_eating_short" not in s),
    ("diarrhoea_sick", lambda s: "diarrhoea" in s and ({"not_eating", "fever"} & s)),
    ("heat_stress_breathing", lambda s: "breathing_difficulty" in s and "heat_stress_signs" in s),
    ("after_calving_off_feed", lambda s: "after_calving" in s and ({"not_eating", "reduced_milk"} & s)),
    ("wound_sick", lambda s: "wound" in s and ({"not_eating", "fever"} & s)),
]

# Which knowledge-base topic best explains a symptom set (used for RAG queries).
TOPIC_HINTS = [
    ({"udder_swelling", "milk_clots", "blood_in_milk"}, "mastitis thanela udder swelling milk clots"),
    ({"mouth_lesions", "foot_lesions"}, "foot and mouth disease FMD khurpaka munhpaka"),
    ({"skin_nodules"}, "lumpy skin disease LSD gaanth"),
    ({"throat_swelling"}, "haemorrhagic septicaemia HS galghotu"),
    ({"bloat"}, "bloat afara pet phoolna"),
    ({"cannot_stand", "after_calving"}, "milk fever after calving down cow"),
    ({"retained_placenta"}, "retained placenta jer"),
    ({"difficult_calving"}, "difficult calving dystocia"),
    ({"calf_weak", "diarrhoea", "dehydration"}, "calf diarrhoea dast dehydration"),
    ({"ticks"}, "ticks kilni"),
    ({"heat_stress_signs"}, "heat stress"),
    ({"poisoning"}, "poisoning zeher"),
    ({"abortion"}, "abortion brucellosis"),
    ({"cough", "nasal_discharge", "breathing_difficulty"}, "pneumonia cough breathing"),
    ({"wound", "heavy_bleeding"}, "wounds injury bleeding"),
    ({"repeat_breeding", "no_heat"}, "repeat breeding heat signs artificial insemination"),
    ({"fever", "not_eating", "high_fever", "reduced_milk"}, "fever not eating reduced milk general"),
]

MAX_QUESTIONS = 3


@dataclass
class TriageResult:
    urgency: str
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"urgency": self.urgency, "reasons": self.reasons}


def classify(symptoms: set[str]) -> TriageResult:
    s = set(symptoms)
    reasons = [name for name, rule in EMERGENCY_RULES if rule(s)]
    if reasons:
        return TriageResult("emergency", reasons)
    reasons = sorted(s & VET_24H_SYMPTOMS) + [name for name, rule in VET_24H_RULES if rule(s)]
    if reasons:
        return TriageResult("vet_24h", reasons)
    return TriageResult("monitor", sorted(s - {"not_eating_short", "duration_over_1_day"}) or ["no_red_flags"])


def max_level(a: str, b: str) -> str:
    return a if LEVELS.index(a) >= LEVELS.index(b) else b


def is_red_flag(symptoms: set[str]) -> bool:
    return classify(symptoms).urgency == "emergency"


def topic_query(symptoms: set[str]) -> str:
    """Specific topics (udder, mouth/feet, skin...) win over the generic fever/off-feed topic."""
    generic = TOPIC_HINTS[-1][1]
    best, best_overlap = generic, 0
    for keys, q in TOPIC_HINTS[:-1]:
        ov = len(keys & symptoms)
        if ov > best_overlap:
            best, best_overlap = q, ov
    return best


# ------------------------------------------------------------------ dialogue state
def new_session(animal_id: int | None, animal_name: str | None, symptoms: list[str], origin: str = "farmer") -> dict:
    return {"animal_id": animal_id, "animal_name": animal_name, "symptoms": sorted(set(symptoms)),
            "ruled_out": [], "asked": [], "answers": {}, "last_question": None, "origin": origin}


def next_question(state: dict) -> str | None:
    if len(state["asked"]) >= MAX_QUESTIONS:
        return None
    sym = set(state["symptoms"])
    if is_red_flag(sym):
        return None
    primary = next((s for s in state["symptoms"] if s in L.QUESTION_PLAN), None)
    plan = list(L.QUESTION_PLAN.get(primary or "_default", L.QUESTION_PLAN["_default"]))
    if "not_eating" in sym and "q_since" not in plan:
        plan.append("q_since")
    for qid in plan:
        if qid in state["asked"]:
            continue
        target = L.QUESTIONS[qid]["symptom"]
        if target in sym or target in state["ruled_out"]:
            continue
        if qid == "q_eating" and ("not_eating" in sym):
            continue
        if qid == "q_since" and ("not_eating_short" in sym or "duration_over_1_day" in sym):
            continue
        return qid
    return None


def duration_answer(text: str) -> str | None:
    """'2 din se' / 'kal se' / 'hafte bhar' -> yes (more than a day); 'aaj subah se' / 'abhi' -> no."""
    t = text.lower()
    m = re.search(r"(\d+)\s*(din|dino|दिन)", t)
    if m:
        return "yes" if int(m.group(1)) >= 1 else "no"
    if re.search(r"\b(\d+|one|two|three|few|some|many|several)\s+hours?\b|\b(today|this\s+morning|this\s+evening|just\s+now|since\s+morning)\b", t):
        return "no"
    if re.search(r"\b(\d+|two|three|four|five|six|seven|few|many|several)\s+(days|weeks)\b|\b(yesterday|last\s+night|a\s+week|a\s+month)\b", t):
        return "yes"
    if re.search(r"\b(kal|parso|parson|hafte|hafta|week|mahine)\b|कल|परसों|हफ़्ते|हफ्ते", t):
        return "yes"
    if re.search(r"\b(aaj|abhi|subah se|shaam se|thodi der)\b|आज|अभी", t):
        return "no"
    return None


def apply_answer(state: dict, answer_text: str, extra_symptoms: list[str]) -> dict:
    """Update the session with the farmer's reply to ``state['last_question']``."""
    qid = state.get("last_question")
    sym = set(state["symptoms"]) | set(extra_symptoms)
    ruled = set(state["ruled_out"])
    if qid:
        q = L.QUESTIONS[qid]
        yn = L.yes_no(answer_text)
        if qid == "q_since" and yn is None:
            yn = duration_answer(answer_text)
        state["answers"][qid] = yn or "unclear"
        target = q["symptom"]
        explicit = target in extra_symptoms
        if not explicit and yn is not None:
            present = (yn == "yes") if q["polarity"] == "present" else (yn == "no")
            if present:
                sym.add(target)
            else:
                ruled.add(target)
                if qid == "q_eating":
                    sym.discard("not_eating")
                if qid == "q_since" and "not_eating" in sym:
                    sym.add("not_eating_short")
        if qid == "q_udder" and yn == "yes":
            sym.add("udder_swelling")
        if qid == "q_mouth_foot" and yn == "yes" and "foot_lesions" not in sym:
            sym.add("foot_lesions") if re.search(r"khur|hoof|hooves|feet|foot|leg|limp|खुर|पैर", answer_text.lower()) else None
        if qid == "q_since" and "duration_over_1_day" in sym:
            sym.discard("not_eating_short")
    state["symptoms"] = sorted(sym)
    state["ruled_out"] = sorted(ruled - sym)
    state["last_question"] = None
    return state
