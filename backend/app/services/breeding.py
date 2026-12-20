"""Breeding and reproduction calculations (pure functions + DB helpers).

Constants follow the project overview (heat about every 21 days, calving about 280 days
for cows and 310 for buffalo) and standard extension practice.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Animal, Insemination

HEAT_CYCLE_DAYS = 21
HEAT_WINDOW_DAYS = 2  # cycle is 18-24 days; show +/- 2 days
GESTATION_DAYS = {"cow": 280, "buffalo": 310}
PREGNANCY_CHECK_AFTER_AI_DAYS = 60
DRY_OFF_BEFORE_CALVING_DAYS = 60
FIRST_HEAT_AFTER_CALVING_DAYS = {"cow": 45, "buffalo": 60}
REPEAT_BREEDER_AI_COUNT = 3


@dataclass
class BreedingStatus:
    animal_id: int
    animal_name: str
    species: str
    state: str  # open | inseminated | pregnant | heifer | not_applicable
    last_ai_date: date | None = None
    ai_count_this_cycle: int = 0
    next_heat_date: date | None = None
    heat_window: tuple[date, date] | None = None
    pregnancy_check_date: date | None = None
    expected_calving_date: date | None = None
    dry_off_date: date | None = None
    days_in_milk: int | None = None
    days_pregnant: int | None = None
    repeat_breeder: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k, v in list(d.items()):
            if isinstance(v, date):
                d[k] = v.isoformat()
        if self.heat_window:
            d["heat_window"] = [self.heat_window[0].isoformat(), self.heat_window[1].isoformat()]
        return d


def expected_calving(ai_date: date, species: str) -> date:
    return ai_date + timedelta(days=GESTATION_DAYS.get(species, 280))


def dry_off_date(calving: date) -> date:
    return calving - timedelta(days=DRY_OFF_BEFORE_CALVING_DAYS)


def pregnancy_check_date(ai_date: date) -> date:
    return ai_date + timedelta(days=PREGNANCY_CHECK_AFTER_AI_DAYS)


def next_heat_from(base: date, today: date) -> date:
    """First predicted heat on/after ``today`` given a reference heat/AI date."""
    if base >= today:
        return base
    cycles = (today - base).days // HEAT_CYCLE_DAYS
    candidate = base + timedelta(days=cycles * HEAT_CYCLE_DAYS)
    if candidate < today - timedelta(days=HEAT_WINDOW_DAYS):
        candidate += timedelta(days=HEAT_CYCLE_DAYS)
    return candidate


def ai_timing_advice(heat_seen_session: str) -> str:
    """AM-PM rule: heat seen in the morning -> inseminate in the evening, and vice versa."""
    return "evening_same_day" if heat_seen_session == "morning" else "next_morning"


def compute_status(animal: Animal, inseminations: list[Insemination], today: date) -> BreedingStatus:
    st = BreedingStatus(animal_id=animal.id, animal_name=animal.name, species=animal.species, state="open")
    if animal.sex != "F" or animal.status in ("sold", "dead", "calf"):
        st.state = "not_applicable"
        return st
    if animal.last_calving_date:
        st.days_in_milk = (today - animal.last_calving_date).days if animal.status == "milking" else None

    since = animal.last_calving_date or date.min
    cycle_ais = sorted((i for i in inseminations if i.date > since), key=lambda i: i.date)
    st.ai_count_this_cycle = len(cycle_ais)
    last_ai = cycle_ais[-1] if cycle_ais else None
    st.last_ai_date = last_ai.date if last_ai else None

    if last_ai and (last_ai.pregnancy_result == "positive" or animal.is_pregnant):
        st.state = "pregnant"
        st.expected_calving_date = expected_calving(last_ai.date, animal.species)
        st.dry_off_date = dry_off_date(st.expected_calving_date)
        st.days_pregnant = (today - last_ai.date).days
        return st

    if last_ai and last_ai.pregnancy_result == "pending":
        st.state = "inseminated"
        st.pregnancy_check_date = pregnancy_check_date(last_ai.date)
        st.expected_calving_date = expected_calving(last_ai.date, animal.species)
        st.dry_off_date = dry_off_date(st.expected_calving_date)
        # If she does not conceive she returns to heat ~21 days after AI: watch for it.
        st.next_heat_date = next_heat_from(last_ai.date + timedelta(days=HEAT_CYCLE_DAYS), today)
        if (today - last_ai.date).days > HEAT_CYCLE_DAYS + HEAT_WINDOW_DAYS:
            st.next_heat_date = None  # past the first return window; wait for the pregnancy check
        st.notes.append("watch_return_heat")
    else:
        # Open animal: base the prediction on the latest observed heat / failed AI / calving.
        bases: list[date] = []
        if animal.last_heat_date:
            bases.append(animal.last_heat_date)
        if last_ai:
            bases.append(last_ai.date)
        if not bases and animal.last_calving_date:
            first = animal.last_calving_date + timedelta(days=FIRST_HEAT_AFTER_CALVING_DAYS.get(animal.species, 45))
            bases.append(first)
            st.notes.append("first_heat_after_calving_estimate")
        if not bases and animal.status == "heifer":
            st.state = "heifer"
            st.notes.append("no_heat_history")
        if bases:
            st.next_heat_date = next_heat_from(max(bases), today)

    if st.next_heat_date:
        st.heat_window = (
            st.next_heat_date - timedelta(days=HEAT_WINDOW_DAYS),
            st.next_heat_date + timedelta(days=HEAT_WINDOW_DAYS),
        )
    failed = [i for i in cycle_ais if i.pregnancy_result == "negative"]
    if len(failed) >= REPEAT_BREEDER_AI_COUNT:
        st.repeat_breeder = True
        st.notes.append("repeat_breeder_see_vet")
    return st


def status_for_animal(db: Session, animal: Animal, today: date) -> BreedingStatus:
    ais = list(db.scalars(select(Insemination).where(Insemination.animal_id == animal.id)))
    return compute_status(animal, ais, today)


def herd_calendar(db: Session, farmer_id: int, today: date, horizon_days: int = 60) -> list[dict]:
    """Upcoming breeding events for the whole herd within ``horizon_days``."""
    end = today + timedelta(days=horizon_days)
    events: list[dict] = []
    animals = db.scalars(select(Animal).where(Animal.farmer_id == farmer_id, Animal.sex == "F"))
    for a in animals:
        st = status_for_animal(db, a, today)
        for kind, d in (
            ("heat", st.next_heat_date),
            ("pregnancy_check", st.pregnancy_check_date),
            ("dry_off", st.dry_off_date),
            ("calving", st.expected_calving_date),
        ):
            if d and today - timedelta(days=7) <= d <= end:
                events.append({"animal_id": a.id, "animal_name": a.name, "kind": kind, "date": d.isoformat(), "state": st.state})
    events.sort(key=lambda e: e["date"])
    return events


def constants() -> dict:
    """Breeding rules used by the calculator (shown in the UI so farmers and vets can check them)."""
    return {"heat_cycle_days": HEAT_CYCLE_DAYS, "heat_window_days": HEAT_WINDOW_DAYS, "gestation_days": GESTATION_DAYS,
            "pregnancy_check_after_ai_days": PREGNANCY_CHECK_AFTER_AI_DAYS,
            "dry_off_before_calving_days": DRY_OFF_BEFORE_CALVING_DAYS,
            "first_heat_after_calving_days": FIRST_HEAT_AFTER_CALVING_DAYS, "repeat_breeder_ai_count": REPEAT_BREEDER_AI_COUNT,
            "ai_rule": "Heat seen in the morning -> AI the same evening; seen in the evening -> AI next morning."}
