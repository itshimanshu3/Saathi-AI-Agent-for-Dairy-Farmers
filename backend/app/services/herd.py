"""Herd register helpers: lookup, summaries and record writes."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Animal, HealthCase, Insemination, MilkRecord, Treatment, Vaccination
from app.services import breeding, yield_monitor

TAG_RE = re.compile(r"^\d{12}$")


def validate_tag(tag: str) -> bool:
    return bool(TAG_RE.match(tag or ""))


def herd(db: Session, farmer_id: int, include_inactive: bool = False) -> list[Animal]:
    q = select(Animal).where(Animal.farmer_id == farmer_id)
    if not include_inactive:
        q = q.where(Animal.status.notin_(("sold", "dead")))
    return list(db.scalars(q.order_by(Animal.name)))


def _norm(s: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]", "", s.lower())


# Everyday words that fuzzy-match common cow names ("kal" ~ "Kali", "rani" stays a name).
COMMON_WORDS = {"kal", "kala", "aaj", "aur", "bhi", "sab", "raat", "rat", "sham", "shaam", "subah", "dono", "gaay",
                "gay", "gai", "doodh", "dudh", "diya", "diye", "kam", "hai", "tha", "thi", "nahi", "mein", "din", "bahut",
                "thoda", "than", "pet", "pair", "munh", "naak", "gala", "garmi", "ganda", "dhai",
                "dedh", "sava", "paune", "saadhe", "litre", "liter", "ltr", "lit", "kilo", "kitna", "kitni", "kaun", "kab"}


def match_animals(animals: list[Animal], text: str, threshold: int = 85) -> list[tuple[Animal, int, int]]:
    """Find animals mentioned in ``text``. Returns (animal, score, position) sorted by position.

    Matches Roman or Devanagari names token-by-token with fuzzy matching (so "gori" ~ "Gauri"),
    and tag numbers (full 12 digits, or "tag 4521" for the last 4 digits).
    """
    found: dict[int, tuple[Animal, int, int]] = {}
    tokens = [(m.group(0), m.start()) for m in re.finditer(r"[\wऀ-ॿ]+", text)]
    for a in animals:
        names = [n for n in (a.name, a.name_hi) if n]
        for tok, pos in tokens:
            nt = _norm(tok)
            if len(nt) < 3 and not re.search(r"[\u0900-\u097F]", nt):
                continue
            for n in names:
                nn = _norm(n)
                if nt != nn and nt in COMMON_WORDS:
                    continue  # never fuzzy-match an everyday word to a name
                score = 100 if nt == nn else int(fuzz.ratio(nt, nn))
                # allow Hindi oblique/possessive endings: "gauri" vs "gauriko" are split already;
                if score >= threshold and (a.id not in found or found[a.id][1] < score):
                    found[a.id] = (a, score, pos)
        for m in re.finditer(r"\d{12}", text):
            if m.group(0) == a.tag_id:
                found[a.id] = (a, 100, m.start())
        for m in re.finditer(r"(?:tag|टैग)\s*(?:no\.?|number|नंबर)?\s*(\d{4})\b", text, re.IGNORECASE):
            if a.tag_id.endswith(m.group(1)):
                found[a.id] = (a, 100, m.start())
    return sorted(found.values(), key=lambda t: t[2])


def daily_yield(db: Session, animal_id: int, d: date) -> float | None:
    total = db.scalar(select(func.sum(MilkRecord.litres)).where(MilkRecord.animal_id == animal_id, MilkRecord.date == d))
    return float(total) if total is not None else None


def avg_yield(db: Session, animal_id: int, end: date, days: int) -> float | None:
    start = end - timedelta(days=days - 1)
    rows = db.execute(
        select(MilkRecord.date, func.sum(MilkRecord.litres)).where(
            MilkRecord.animal_id == animal_id, MilkRecord.date >= start, MilkRecord.date <= end
        ).group_by(MilkRecord.date)
    ).all()
    if not rows:
        return None
    return float(sum(r[1] for r in rows) / len(rows))


def animal_summary(db: Session, animal: Animal, today: date) -> dict:
    bst = breeding.status_for_animal(db, animal, today)
    last_vacc = db.scalars(
        select(Vaccination).where(Vaccination.animal_id == animal.id).order_by(Vaccination.date_given.desc()).limit(5)
    ).all()
    open_cases = db.scalars(
        select(HealthCase).where(HealthCase.animal_id == animal.id, HealthCase.status == "open").order_by(HealthCase.created_at.desc())
    ).all()
    drop = yield_monitor.check_animal(db, animal, today) if animal.status == "milking" else None
    age_years = round((today - animal.date_of_birth).days / 365.25, 1) if animal.date_of_birth else None
    return {
        "id": animal.id, "name": animal.name, "name_hi": animal.name_hi, "tag_id": animal.tag_id,
        "species": animal.species, "breed": animal.breed, "sex": animal.sex, "age_years": age_years,
        "status": animal.status, "lactation_number": animal.lactation_number,
        "last_calving_date": animal.last_calving_date.isoformat() if animal.last_calving_date else None,
        "weight_kg": animal.weight_kg, "is_pregnant": animal.is_pregnant, "notes": animal.notes,
        "milk_today": daily_yield(db, animal.id, today), "milk_yesterday": daily_yield(db, animal.id, today - timedelta(days=1)),
        "milk_avg_7d": _r(avg_yield(db, animal.id, today - timedelta(days=1), 7)),
        "breeding": bst.to_dict(),
        "recent_vaccinations": [{"code": v.vaccine_code, "date": v.date_given.isoformat()} for v in last_vacc],
        "open_health_cases": [{"id": c.id, "urgency": c.urgency, "symptoms": c.symptoms, "created_at": c.created_at.isoformat()} for c in open_cases],
        "yield_check": drop.to_dict() if drop else None,
    }


def _r(v: float | None) -> float | None:
    return round(v, 2) if v is not None else None


def milk_summary(db: Session, farmer_id: int, start: date, end: date, animal_id: int | None = None) -> dict:
    q = (
        select(Animal.id, Animal.name, func.sum(MilkRecord.litres), func.count(func.distinct(MilkRecord.date)))
        .join(MilkRecord, MilkRecord.animal_id == Animal.id)
        .where(Animal.farmer_id == farmer_id, MilkRecord.date >= start, MilkRecord.date <= end)
        .group_by(Animal.id, Animal.name)
    )
    if animal_id:
        q = q.where(Animal.id == animal_id)
    rows = db.execute(q).all()
    per: list[dict[str, Any]] = [{"animal_id": r[0], "animal_name": r[1], "litres": round(float(r[2]), 1), "days": r[3],
            "avg_per_day": round(float(r[2]) / r[3], 2) if r[3] else 0} for r in rows]
    per.sort(key=lambda x: -x["litres"])
    return {"start": start.isoformat(), "end": end.isoformat(), "total_litres": round(sum(p["litres"] for p in per), 1), "animals": per}


# ------------------------------------------------------------------ writes
def save_milk(db: Session, animal: Animal, d: date, session: str, litres: float, fat: float | None = None,
              snf: float | None = None, source: str = "web") -> MilkRecord:
    if not 0 <= litres <= 60:
        raise ValueError("litres out of range (0-60)")
    if session not in ("morning", "evening"):
        raise ValueError("session must be morning or evening")
    rec = db.scalar(select(MilkRecord).where(MilkRecord.animal_id == animal.id, MilkRecord.date == d, MilkRecord.session == session))
    if rec is None:
        rec = MilkRecord(animal_id=animal.id, date=d, session=session, litres=litres, fat_pct=fat, snf_pct=snf, source=source)
        db.add(rec)
    else:
        rec.litres, rec.source = litres, source
        if fat is not None:
            rec.fat_pct = fat
        if snf is not None:
            rec.snf_pct = snf
    if animal.status in ("dry", "heifer") and litres > 0:
        animal.status = "milking"
    db.flush()
    return rec


def save_vaccination(db: Session, animal: Animal, code: str, d: date, kind: str = "vaccine", notes: str | None = None,
                     source: str = "web") -> Vaccination:
    v = Vaccination(animal_id=animal.id, vaccine_code=code.upper(), kind=kind, date_given=d, notes=notes, source=source)
    db.add(v)
    db.flush()
    return v


def save_insemination(db: Session, animal: Animal, d: date, method: str = "AI", bull: str | None = None,
                      technician: str | None = None, source: str = "web") -> Insemination:
    ins = Insemination(animal_id=animal.id, date=d, method=method, bull_or_semen=bull, technician=technician, source=source)
    animal.last_heat_date = d
    db.add(ins)
    db.flush()
    return ins


def save_pregnancy_result(db: Session, animal: Animal, positive: bool, d: date) -> Insemination | None:
    ins = db.scalars(select(Insemination).where(Insemination.animal_id == animal.id).order_by(Insemination.date.desc())).first()
    if ins is None:
        return None
    ins.pregnancy_result = "positive" if positive else "negative"
    ins.pregnancy_checked_on = d
    animal.is_pregnant = positive
    db.flush()
    return ins


def save_calving(db: Session, animal: Animal, d: date, source: str = "web") -> Animal:
    animal.lactation_number += 1
    animal.last_calving_date = d
    animal.status = "milking"
    animal.is_pregnant = False
    animal.last_heat_date = None
    ins = db.scalars(select(Insemination).where(Insemination.animal_id == animal.id).order_by(Insemination.date.desc())).first()
    if ins and ins.pregnancy_result != "negative":
        ins.pregnancy_result = "positive"
    db.flush()
    return animal


def save_heat(db: Session, animal: Animal, d: date) -> Animal:
    animal.last_heat_date = d
    db.flush()
    return animal


def save_treatment(db: Session, animal: Animal, d: date, condition: str, treated_by: str | None = None,
                   notes: str | None = None, source: str = "web") -> Treatment:
    t = Treatment(animal_id=animal.id, date=d, condition=condition, treated_by=treated_by, notes=notes, source=source)
    db.add(t)
    db.flush()
    return t
