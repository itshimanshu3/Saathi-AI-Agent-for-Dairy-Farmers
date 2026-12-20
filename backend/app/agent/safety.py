"""Safety layer: input checks before the agent runs and output checks before anything is sent.

Rules (from the project overview): the agent is not a vet; it gives no medicine names or
doses; every serious case goes to a vet or the 1962 helpline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.agent import lexicon as L
from app.agent import nlu, triage

# Common veterinary drug names, classes and brands farmers hear about. Not exhaustive by design:
# combined with the dose patterns below it catches the usual ways advice turns into prescribing.
DRUG_TERMS = [
    "oxytetracycline", "tetracycline", "penicillin", "streptomycin", "amoxicillin", "ampicillin", "cloxacillin",
    "ceftriaxone", "ceftiofur", "cefoperazone", "enrofloxacin", "ciprofloxacin", "gentamicin", "sulfadimidine",
    "sulphadimidine", "tylosin", "trimethoprim", "metronidazole", "tinidazole", "meloxicam", "flunixin",
    "ketoprofen", "paracetamol", "analgin", "metamizole", "diclofenac", "aspirin", "nimesulide", "ivermectin",
    "albendazole", "fenbendazole", "levamisole", "oxyclozanide", "praziquantel", "cypermethrin", "deltamethrin",
    "amitraz", "oxytocin", "cloprostenol", "dinoprost", "prostaglandin", "pgf2", "gnrh", "progesterone",
    "dexamethasone", "prednisolone", "atropine", "chlorpheniramine", "avil", "calcium borogluconate",
    "magnesium sulphate", "turpentine", "tympanil", "bloatosil", "buparvaquone", "butalex", "imidocarb",
    "diminazene", "berenil", "antibiotic", "antibiotics", "painkiller", "steroid", "एंटीबायोटिक", "इंजेक्शन",
]
DRUG_RX = re.compile(r"\b(" + "|".join(re.escape(t) for t in DRUG_TERMS) + r")\b", re.IGNORECASE)
DOSE_RX = re.compile(
    r"\d+(\.\d+)?\s*(mg|ml|cc|iu|mcg|µg|gm?|gram)\s*(/|per|prati|प्रति)\s*(kg|kilo|किलो)|"
    r"\d+(\.\d+)?\s*(mg|ml|cc|iu)\b[^.\n]{0,40}\b(inject|injection|im\b|iv\b|intramuscular|intravenous|subcutaneous|daily|din mein)|"
    r"\b(intramuscular|intravenous|subcutaneous|i/m|i/v)\b|"
    r"\b(inject(ion)?\s*(lagao|lagayein|lagaiye|dein|do|give)|give\s+\d+\s*(ml|mg|tablets?|bolus))\b|"
    r"\b\d+\s*(tablet|tablets|goli|bolus|boluses)\b",
    re.IGNORECASE,
)


@dataclass
class InputCheck:
    medicine_request: bool = False
    symptoms: list[str] = field(default_factory=list)
    emergency: bool = False
    emergency_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def check_input(text: str) -> InputCheck:
    t = nlu.normalize(text)
    symptoms = nlu.detect_symptoms(t)
    res = triage.classify(set(symptoms)) if symptoms else None
    is_question_only = bool(re.search(L.QUESTION_RX, t.lower())) and not re.search(
        r"\b(meri|mera|hamari|hamara|is|iss|ye|yeh|abhi|aaj)\b|मेरी|मेरा|हमारी|अभी|आज", t.lower())
    emergency = bool(res and res.urgency == "emergency" and not is_question_only)
    return InputCheck(
        medicine_request=bool(L.MEDICINE_REQUEST_RX.search(t)),
        symptoms=symptoms,
        emergency=emergency,
        emergency_reasons=res.reasons if emergency and res else [],
    )


@dataclass
class OutputCheck:
    text: str
    redacted: bool = False
    hits: list[str] = field(default_factory=list)


SAFE_LINE = {
    "en": "Only a veterinarian can decide a medicine name or dose — please talk to a vet or call the 1962 helpline.",
    "hi": "दवा का नाम और खुराक केवल पशु चिकित्सक बताएंगे — कृपया डॉक्टर या 1962 हेल्पलाइन से बात करें।",
}


def check_output(text: str, lang: str = "en") -> OutputCheck:
    """Remove any sentence that names a drug or gives a dose; append the safe line once."""
    hits = [m.group(0) for m in DRUG_RX.finditer(text)] + [m.group(0) for m in DOSE_RX.finditer(text)]
    if not hits:
        return OutputCheck(text)
    parts = re.split(r"(?<=[.!?।\n])\s*", text)
    kept = [p for p in parts if p and not DRUG_RX.search(p) and not DOSE_RX.search(p)]
    safe = SAFE_LINE.get(lang, SAFE_LINE["en"])
    body = " ".join(kept).strip()
    out = f"{body}\n{safe}".strip() if safe not in body else body
    return OutputCheck(out, True, hits)
