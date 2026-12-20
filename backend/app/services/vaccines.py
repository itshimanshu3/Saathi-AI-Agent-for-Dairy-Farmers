"""Vaccination and deworming planner driven by the state schedule data file."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.models import Animal, Vaccination

DUE_SOON_DAYS = 14


@lru_cache
def load_schedule() -> dict:
    with open(DATA_DIR / "vaccine_schedule_mp.json", encoding="utf-8") as fh:
        return json.load(fh)


def schedule_items() -> list[dict]:
    return load_schedule()["items"]


def item_by_code(code: str) -> dict | None:
    code = code.upper()
    return next((i for i in schedule_items() if i["code"] == code), None)


def add_months(d: date, months: float) -> date:
    whole = int(months)
    extra_days = round((months - whole) * 30)
    y, m = divmod(d.month - 1 + whole, 12)
    year, month = d.year + y, m + 1
    day = min(d.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return date(year, month, day) + timedelta(days=extra_days)


def age_months(animal: Animal, today: date) -> float | None:
    if not animal.date_of_birth:
        return None
    return (today - animal.date_of_birth).days / 30.44


def _next_season_start(after: date, months: list[int]) -> date:
    first = min(months)
    candidate = date(after.year, first, 1)
    if candidate <= after:
        candidate = date(after.year + 1, first, 1)
    return candidate


@dataclass
class DueItem:
    animal_id: int
    animal_name: str
    code: str
    kind: str
    name: str
    due_date: date | None
    status: str  # overdue | due_soon | upcoming | done | not_applicable
    last_given: date | None
    note: str
    name_hi: str = ""
    note_hi: str = ""

    def to_dict(self) -> dict:
        return {
            "animal_id": self.animal_id,
            "animal_name": self.animal_name,
            "code": self.code,
            "kind": self.kind,
            "name": self.name,
            "name_hi": self.name_hi,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "status": self.status,
            "last_given": self.last_given.isoformat() if self.last_given else None,
            "note": self.note,
            "note_hi": self.note_hi,
        }


def plan_for_animal(animal: Animal, history: list[Vaccination], today: date) -> list[DueItem]:
    out: list[DueItem] = []
    if animal.status in ("sold", "dead"):
        return out
    age = age_months(animal, today)
    for item in schedule_items():
        if animal.species not in item["species"]:
            continue
        code = item["code"]
        given = sorted(v.date_given for v in history if v.vaccine_code.upper() == code)
        last = given[-1] if given else None

        def mk(due: date | None, status: str, note: tuple[str, str] = ("", ""), item: dict = item, code: str = code,
               last: date | None = last) -> DueItem:
            return DueItem(animal.id, animal.name, code, item["kind"], item["name_en"], due, status, last,
                           note[0] or item.get("note", ""), item.get("name_hi", ""), note[1] or item.get("note_hi", ""))

        if item.get("sex") and animal.sex != item["sex"]:
            continue
        max_age = item.get("max_age_months")
        once_only = item.get("repeat_every_months") is None and not item.get("booster_after_days")

        if not given:
            if age is not None and age < item["first_dose_age_months"]:
                due = add_months(animal.date_of_birth, item["first_dose_age_months"])  # type: ignore[arg-type]
            elif max_age is not None and (age is None or age > max_age):
                out.append(mk(None, "not_applicable", ("Age window passed / unknown", "उम्र की सीमा निकल गई / उम्र पता नहीं")))
                continue
            elif item.get("season_months") and today.month not in item["season_months"]:
                due = _next_season_start(today, item["season_months"])
            else:
                due = today  # never recorded and eligible: due now
        elif once_only:
            out.append(mk(None, "done"))
            continue
        elif len(given) == 1 and item.get("booster_after_days") and (age is None or age < 24):
            due = given[0] + timedelta(days=item["booster_after_days"])
            if due < today - timedelta(days=60):
                due = add_months(last, item["repeat_every_months"])  # type: ignore[arg-type]
        else:
            assert last is not None  # this branch only runs when doses were recorded
            due = add_months(last, item["repeat_every_months"])  # type: ignore[arg-type]
            if item.get("season_months"):
                due = max(due - timedelta(days=60), _next_season_start(last, item["season_months"]))

        if due < today:
            status = "overdue"
        elif due <= today + timedelta(days=DUE_SOON_DAYS):
            status = "due_soon"
        else:
            status = "upcoming"
        out.append(mk(due, status))
    return out


def plan_for_herd(db: Session, farmer_id: int, today: date) -> list[dict]:
    animals = list(db.scalars(select(Animal).where(Animal.farmer_id == farmer_id)))
    ids = [a.id for a in animals]
    hist = list(db.scalars(select(Vaccination).where(Vaccination.animal_id.in_(ids)))) if ids else []
    rows: list[dict] = []
    for a in animals:
        rows.extend(d.to_dict() for d in plan_for_animal(a, [h for h in hist if h.animal_id == a.id], today))
    order = {"overdue": 0, "due_soon": 1, "upcoming": 2, "done": 3, "not_applicable": 4}
    rows.sort(key=lambda r: (order[r["status"]], r["due_date"] or "9999"))
    return rows
