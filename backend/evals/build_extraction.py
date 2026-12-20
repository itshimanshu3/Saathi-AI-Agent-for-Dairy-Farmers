"""Builds evals/data/extraction_samples.json: 100 milk-logging messages with gold records.

80 are generated from varied templates (deterministic seed) and 20 are hand-written messy
messages. None are real farmer messages - collecting those is BLOCKERS.md B10.
Dates are relative ("today"/"yesterday") so the set works on any day.

    python -m evals.build_extraction
"""

from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).parent / "data" / "extraction_samples.json"

NAMES = {"Gauri": "गौरी", "Lakshmi": "लक्ष्मी", "Bhuri": "भूरी", "Kali": "काली", "Rani": "रानी", "Nandini": "नंदिनी", "Kamdhenu": "कामधेनु"}
MORNING = ["subah", "subha", "savere", "morning", "subah ko"]
EVENING = ["shaam", "sham", "shaam ko", "evening", "raat"]
UNITS = ["litre", "liter", "ltr", "L", "lit"]
VERBS = ["diya", "di", "nikla", "hua", "", "dudh diya", "doodh diya"]
HALF = {1.5: "dedh", 2.5: "dhai"}

HAND = [
    ("Gauri ka 6 aur Lakshmi ka 5, subah", [("Gauri", "morning", 6.0, 0), ("Lakshmi", "morning", 5.0, 0)]),
    ("aaj subah gauri 7.5 ltr", [("Gauri", "morning", 7.5, 0)]),
    ("Bhuri - shaam - 6 litre", [("Bhuri", "evening", 6.0, 0)]),
    ("kal shaam Kali ne 5 litre doodh diya tha", [("Kali", "evening", 5.0, 1)]),
    ("Rani subah 4 shaam 3.5", [("Rani", "morning", 4.0, 0), ("Rani", "evening", 3.5, 0)]),
    ("Nandini ne dhai litre diya subah", [("Nandini", "morning", 2.5, 0)]),
    ("Gauri aur Lakshmi dono ne 6-6 litre diya shaam ko", [("Gauri", "evening", 6.0, 0), ("Lakshmi", "evening", 6.0, 0)]),
    ("सुबह गौरी 6 लीटर, लक्ष्मी 5 लीटर", [("Gauri", "morning", 6.0, 0), ("Lakshmi", "morning", 5.0, 0)]),
    ("भूरी ने शाम को साढ़े 7 लीटर दूध दिया", [("Bhuri", "evening", 7.5, 0)]),
    ("Kamdhenu 8 litre morning", [("Kamdhenu", "morning", 8.0, 0)]),
    ("tag 4528 subah 9 litre", [("Bhuri", "morning", 9.0, 0)]),
    ("Lakshmi ne aaj shaam sirf 3 litre diya", [("Lakshmi", "evening", 3.0, 0)]),
    ("subah Gauri 6, Kali 5, Rani 4 litre", [("Gauri", "morning", 6.0, 0), ("Kali", "morning", 5.0, 0), ("Rani", "morning", 4.0, 0)]),
    ("Gauri ne kal subah 6 litre aur shaam ko 5 litre diya", [("Gauri", "morning", 6.0, 1), ("Gauri", "evening", 5.0, 1)]),
    ("gauri  6 litre  subah  fat 4.2", [("Gauri", "morning", 6.0, 0)]),
    ("Kali ka doodh shaam 5.5 L", [("Kali", "evening", 5.5, 0)]),
    ("नंदिनी ने सुबह डेढ़ लीटर दिया", [("Nandini", "morning", 1.5, 0)]),
    ("Rani ne savere paune 5 litre diya", [("Rani", "morning", 4.75, 0)]),
    ("Bhuri sava 6 litre shaam", [("Bhuri", "evening", 6.25, 0)]),
    ("Lakshmi aur Nandini ne subah 4 aur 3 litre diya", [("Lakshmi", "morning", 4.0, 0), ("Nandini", "morning", 3.0, 0)]),
]


def litres_text(v: float, rng: random.Random, devanagari: bool) -> str:
    if v in HALF and not devanagari and rng.random() < 0.5:
        return HALF[v]
    if v == int(v):
        return str(int(v))
    if v - int(v) == 0.5 and rng.random() < 0.3 and not devanagari:
        return f"saadhe {int(v)}"
    return f"{v}"


def build(seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    out = []
    names = list(NAMES)
    for i in range(80):
        kind = rng.choice(["single", "single", "single", "two", "both_sessions", "yesterday", "devanagari"])
        recs, text = [], ""
        if kind in ("single", "yesterday"):
            n = rng.choice(names)
            sess = rng.choice(["morning", "evening"])
            v = rng.choice([3, 4, 5, 6, 7, 8, 9, 10, 1.5, 2.5, 4.5, 5.5, 6.5, 7.5, 12])
            sw = rng.choice(MORNING if sess == "morning" else EVENING)
            day = "kal" if kind == "yesterday" else rng.choice(["aaj", ""])
            tpl = rng.choice(["{n} ne {d} {s} {v} {u} {verb}", "{d} {s} {n} {v} {u}", "{n} {d} {s} {v} {u} {verb}", "{n} ka {d} {s} ka doodh {v} {u}"])
            text = tpl.format(n=n if rng.random() > 0.2 else n.lower(), d=day, s=sw, v=litres_text(v, rng, False), u=rng.choice(UNITS),
                              verb=rng.choice(VERBS))
            recs = [(n, sess, float(v), 1 if kind == "yesterday" else 0)]
        elif kind == "two":
            a, b = rng.sample(names, 2)
            sess = rng.choice(["morning", "evening"])
            va, vb = rng.choice([4, 5, 6, 7, 8]), rng.choice([3, 4, 5, 6, 9])
            sw = rng.choice(MORNING if sess == "morning" else EVENING)
            sep = rng.choice([" aur ", ", ", " and "])
            text = rng.choice([f"{a} {va} litre{sep}{b} {vb} litre {sw}", f"{sw} {a} ne {va}{sep}{b} ne {vb} litre diya"])
            recs = [(a, sess, float(va), 0), (b, sess, float(vb), 0)]
        elif kind == "both_sessions":
            n = rng.choice(names)
            m, e = rng.choice([4, 5, 6, 7]), rng.choice([3, 4, 5, 6])
            text = f"{n} ne subah {m} litre aur shaam {e} litre diya"
            recs = [(n, "morning", float(m), 0), (n, "evening", float(e), 0)]
        else:
            n = rng.choice(names)
            sess = rng.choice(["morning", "evening"])
            v = rng.choice([4, 5, 6, 7, 8])
            sw = "सुबह" if sess == "morning" else "शाम को"
            text = rng.choice([f"{NAMES[n]} ने {sw} {v} लीटर दूध दिया", f"{sw} {NAMES[n]} {v} लीटर"])
            recs = [(n, sess, float(v), 0)]
        out.append({"id": f"G{i + 1:03d}", "text": " ".join(text.split()), "gold": [list(r) for r in recs], "source": "template"})
    for j, (text, recs) in enumerate(HAND):
        out.append({"id": f"H{j + 1:03d}", "text": text, "gold": [list(r) for r in recs], "source": "hand"})
    return out


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps({"_note": "gold = [animal, session, litres, days_ago]. Synthetic, not real farmer messages.",
                               "samples": data}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {len(data)} samples to {OUT}")
