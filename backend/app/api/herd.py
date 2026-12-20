"""Animals and their records (milk, vaccinations, breeding, treatments)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas import AnimalIn, AnimalPatch, EventIn, MilkIn
from app.db import get_db
from app.deps import get_current_farmer, get_owned_animal
from app.models import Animal, Farmer, HealthCase, Insemination, MilkRecord, Treatment, Vaccination
from app.services import breeding, herd, reminders, vaccines, yield_monitor
from app.timeutil import today

router = APIRouter(prefix="/api/animals", tags=["herd"])


def animal_row(db: Session, a: Animal) -> dict:
    t = today()
    return {"id": a.id, "name": a.name, "name_hi": a.name_hi, "tag_id": a.tag_id, "species": a.species, "breed": a.breed,
            "sex": a.sex, "status": a.status, "lactation_number": a.lactation_number, "weight_kg": a.weight_kg,
            "is_pregnant": a.is_pregnant,
            "last_calving_date": a.last_calving_date.isoformat() if a.last_calving_date else None,
            "date_of_birth": a.date_of_birth.isoformat() if a.date_of_birth else None,
            "milk_yesterday": herd.daily_yield(db, a.id, t - timedelta(days=1)),
            "milk_avg_7d": herd._r(herd.avg_yield(db, a.id, t - timedelta(days=1), 7))}


@router.get("")
def list_animals(include_inactive: bool = False, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> list[dict]:
    return [animal_row(db, a) for a in herd.herd(db, farmer.id, include_inactive)]


@router.post("", status_code=201)
def create_animal(body: AnimalIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    if db.scalar(select(Animal.id).where(Animal.tag_id == body.tag_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This ear-tag number is already registered")
    if db.scalar(select(Animal.id).where(Animal.farmer_id == farmer.id, Animal.name == body.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an animal with this name")
    a = Animal(farmer_id=farmer.id, **body.model_dump())
    db.add(a)
    try:
        db.flush()
        reminders.refresh(db, farmer.id, today())
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Duplicate animal") from e
    return animal_row(db, a)


@router.get("/{animal_id}")
def get_animal(animal_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    t = today()
    out = herd.animal_summary(db, a, t)
    hist = list(db.scalars(select(Vaccination).where(Vaccination.animal_id == a.id)))
    out["vaccine_plan"] = [d.to_dict() for d in vaccines.plan_for_animal(a, hist, t)]
    out["inseminations"] = [{"id": i.id, "date": i.date.isoformat(), "method": i.method, "bull_or_semen": i.bull_or_semen,
                             "pregnancy_result": i.pregnancy_result} for i in
                            db.scalars(select(Insemination).where(Insemination.animal_id == a.id).order_by(Insemination.date.desc()).limit(10))]
    out["treatments"] = [{"id": x.id, "date": x.date.isoformat(), "condition": x.condition, "treated_by": x.treated_by} for x in
                         db.scalars(select(Treatment).where(Treatment.animal_id == a.id).order_by(Treatment.date.desc()).limit(10))]
    out["health_cases"] = [{"id": c.id, "created_at": c.created_at.isoformat(), "urgency": c.urgency, "symptoms": c.symptoms,
                            "status": c.status, "advice": c.advice} for c in
                           db.scalars(select(HealthCase).where(HealthCase.animal_id == a.id).order_by(HealthCase.created_at.desc()).limit(10))]
    return out


@router.patch("/{animal_id}")
def update_animal(animal_id: int, body: AnimalPatch, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] != a.name and db.scalar(
            select(Animal.id).where(Animal.farmer_id == farmer.id, Animal.name == data["name"])):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an animal with this name")
    for k, v in data.items():
        setattr(a, k, v)
    db.commit()
    return animal_row(db, a)


@router.delete("/{animal_id}", status_code=204)
def delete_animal(animal_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> None:
    a = get_owned_animal(animal_id, db, farmer)
    db.delete(a)
    db.commit()


@router.get("/{animal_id}/milk")
def milk_series(animal_id: int, days: int = Query(60, ge=7, le=365), db: Session = Depends(get_db),
                farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    t = today()
    recs = list(db.scalars(select(MilkRecord).where(MilkRecord.animal_id == a.id, MilkRecord.date > t - timedelta(days=days))
                           .order_by(MilkRecord.date, MilkRecord.session)))
    by_day: dict[str, dict] = {}
    for r in recs:
        d = by_day.setdefault(r.date.isoformat(), {"date": r.date.isoformat(), "morning": None, "evening": None, "total": 0.0})
        d[r.session] = r.litres
        d["total"] = round(d["total"] + r.litres, 2)
    check = yield_monitor.check_animal(db, a, t) if a.status == "milking" else None
    fc = yield_monitor.forecast_animal(db, a, t - timedelta(days=1)) if a.status == "milking" else {"method": "none", "points": []}
    return {"animal_id": a.id, "series": list(by_day.values()), "forecast": fc, "yield_check": check.to_dict() if check else None,
            "records": [{"id": r.id, "date": r.date.isoformat(), "session": r.session, "litres": r.litres, "fat_pct": r.fat_pct,
                         "snf_pct": r.snf_pct, "source": r.source} for r in recs[-20:]][::-1]}


@router.post("/{animal_id}/milk", status_code=201)
def add_milk(animal_id: int, body: MilkIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    rec = herd.save_milk(db, a, body.date, body.session, body.litres, body.fat_pct, body.snf_pct, source="web")
    db.commit()
    return {"id": rec.id, "date": rec.date.isoformat(), "session": rec.session, "litres": rec.litres}


@router.delete("/{animal_id}/milk/{record_id}", status_code=204)
def delete_milk(animal_id: int, record_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> None:
    a = get_owned_animal(animal_id, db, farmer)
    rec = db.get(MilkRecord, record_id)
    if rec is None or rec.animal_id != a.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    db.delete(rec)
    db.commit()


@router.post("/{animal_id}/events", status_code=201)
def add_event(animal_id: int, body: EventIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    t = body.type
    if t == "vaccination":
        if not body.vaccine_code:
            raise HTTPException(422, "vaccine_code is required")
        herd.save_vaccination(db, a, body.vaccine_code, body.date, "deworming" if body.vaccine_code == "DEWORM" else "vaccine")
    elif t == "insemination":
        herd.save_insemination(db, a, body.date, body.method or "AI", body.bull_or_semen)
        d = breeding.pregnancy_check_date(body.date)
        reminders.add_reminder(db, farmer.id, a.id, "pregnancy_check", d, f"{a.name}: pregnancy check due", None,
                               f"breed:{a.id}:pregnancy_check:{d}", created_by="farmer")
    elif t == "heat":
        herd.save_heat(db, a, body.date)
    elif t == "calving":
        herd.save_calving(db, a, body.date)
    elif t == "pregnancy":
        if body.positive is None:
            raise HTTPException(422, "positive is required")
        herd.save_pregnancy_result(db, a, body.positive, body.date)
    elif t == "treatment":
        if not body.condition:
            raise HTTPException(422, "condition is required")
        herd.save_treatment(db, a, body.date, body.condition, body.treated_by)
    reminders.refresh(db, farmer.id, today())
    db.commit()
    return {"ok": True, "animal": animal_row(db, a), "breeding": breeding.status_for_animal(db, a, today()).to_dict()}


@router.post("/{animal_id}/health-cases/{case_id}/resolve")
def resolve_case(animal_id: int, case_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = get_owned_animal(animal_id, db, farmer)
    c = db.get(HealthCase, case_id)
    if c is None or c.animal_id != a.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    c.status = "resolved"
    db.commit()
    return {"id": c.id, "status": c.status}
