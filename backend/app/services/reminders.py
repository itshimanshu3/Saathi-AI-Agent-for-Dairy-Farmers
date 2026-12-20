"""Generates de-duplicated reminders from the vaccine plan and the breeding calendar."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent import responses as R
from app.models import Animal, Reminder
from app.services import breeding, vaccines

VACCINE_LOOKAHEAD_DAYS = 7
BREEDING_LOOKAHEAD = {"heat": 3, "pregnancy_check": 7, "dry_off": 7, "calving": 14}

TITLES = {
    "heat": "{name}: expected heat",
    "pregnancy_check": "{name}: pregnancy check due",
    "dry_off": "{name}: stop milking (dry-off)",
    "calving": "{name}: expected calving",
}


def add_reminder(db: Session, farmer_id: int, animal_id: int | None, kind: str, due: date, title: str,
                 detail: str | None, dedupe_key: str, created_by: str = "system") -> Reminder | None:
    exists = db.scalar(select(Reminder).where(Reminder.farmer_id == farmer_id, Reminder.dedupe_key == dedupe_key))
    if exists:
        return None
    r = Reminder(farmer_id=farmer_id, animal_id=animal_id, kind=kind, due_date=due, title=title, detail=detail,
                 dedupe_key=dedupe_key, created_by=created_by)
    try:
        with db.begin_nested():
            db.add(r)
            db.flush()
    except IntegrityError:
        return None
    return r


def refresh(db: Session, farmer_id: int, today: date) -> list[Reminder]:
    created: list[Reminder] = []
    for item in vaccines.plan_for_herd(db, farmer_id, today):
        if item["status"] not in ("overdue", "due_soon") or not item["due_date"]:
            continue
        due = date.fromisoformat(item["due_date"])
        if due > today + timedelta(days=VACCINE_LOOKAHEAD_DAYS):
            continue
        kind = "deworming" if item["kind"] == "deworming" else "vaccination"
        r = add_reminder(db, farmer_id, item["animal_id"], kind, due, f"{item['animal_name']}: {item['name']}",
                         item["note"], f"vacc:{item['animal_id']}:{item['code']}:{item['due_date']}")
        if r:
            created.append(r)
    for ev in breeding.herd_calendar(db, farmer_id, today, horizon_days=max(BREEDING_LOOKAHEAD.values())):
        d = date.fromisoformat(ev["date"])
        if d < today - timedelta(days=1) or d > today + timedelta(days=BREEDING_LOOKAHEAD[ev["kind"]]):
            continue
        r = add_reminder(db, farmer_id, ev["animal_id"], ev["kind"], d, TITLES[ev["kind"]].format(name=ev["animal_name"]),
                         None, f"breed:{ev['animal_id']}:{ev['kind']}:{ev['date']}")
        if r:
            created.append(r)
    db.flush()
    return created


def pending(db: Session, farmer_id: int, today: date, horizon_days: int = 7) -> list[Reminder]:
    return list(db.scalars(
        select(Reminder).where(Reminder.farmer_id == farmer_id, Reminder.status == "pending",
                               Reminder.due_date <= today + timedelta(days=horizon_days)).order_by(Reminder.due_date)
    ))


def localized(r: Reminder, name: str | None, lang: str | None) -> tuple[str, str | None]:
    """Title and detail of a reminder in the farmer's current language.

    Reminders made by the app are re-worded from their key (``vacc:…``, ``breed:…``, ``ai:…``, ``follow:…``),
    so they follow a later language change. Reminders the farmer typed are shown exactly as typed.
    """
    parts = (r.dedupe_key or "").split(":")
    kind = parts[0]
    try:
        if kind == "vacc" and name and len(parts) >= 3:
            item = vaccines.item_by_code(parts[2]) or {}
            note = item.get("note_hi" if lang == "hi" else "note") or r.detail
            return R.t("rem_vaccine", lang, name=name, vaccine=R.vaccine_name(parts[2], lang)), note
        if kind == "breed" and name and len(parts) >= 3 and f"rem_{parts[2]}" in R.T:
            return R.t(f"rem_{parts[2]}", lang, name=name), r.detail
        if kind == "ai" and name and len(parts) >= 3:
            return R.t("rem_ai", lang, name=name, date=R.fmt_date(parts[2], lang)), r.detail
        if kind == "follow":
            codes = [c.strip() for c in (r.detail or "").split(",") if c.strip()]
            return R.t("rem_follow_up", lang, name=name or R.t("animal_word", lang)), (R.symptom_names(codes, lang) or r.detail)
    except ValueError:  # malformed key or date: fall back to the stored text
        pass
    return r.title, r.detail


def to_dict(r: Reminder, animals: dict[int, Animal] | None = None, lang: str | None = R.DEFAULT_LANG) -> dict:
    name = animals[r.animal_id].name if animals and r.animal_id in animals else None
    title, detail = localized(r, name, lang)
    return {"id": r.id, "animal_id": r.animal_id, "animal_name": name,
            "kind": r.kind, "due_date": r.due_date.isoformat(), "title": title, "detail": detail,
            "status": r.status, "created_by": r.created_by}
