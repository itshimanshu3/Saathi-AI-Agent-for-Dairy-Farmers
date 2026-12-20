"""Milk income and per-animal profitability (income minus feed cost)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Animal, Farmer, FeedPrice, MilkRecord, RationPlan
from app.services import ration as ration_svc

DEFAULT_FAT = {"cow": 4.0, "buffalo": 6.5}
DEFAULT_SNF = {"cow": 8.5, "buffalo": 9.0}
MILK_DENSITY = 1.03  # kg per litre


def milk_rate(farmer: Farmer, species: str, fat: float | None, snf: float | None) -> float:
    """Price per litre under the farmer's pricing scheme."""
    if farmer.milk_price_mode == "flat":
        return farmer.flat_price_per_litre
    fat = fat if fat is not None else DEFAULT_FAT.get(species, 4.0)
    snf = snf if snf is not None else DEFAULT_SNF.get(species, 8.5)
    kg = MILK_DENSITY
    return kg * (fat / 100 * farmer.price_per_kg_fat + snf / 100 * farmer.price_per_kg_snf)


def farmer_prices(db: Session, farmer_id: int) -> tuple[dict[str, float], list[str]]:
    rows = list(db.scalars(select(FeedPrice).where(FeedPrice.farmer_id == farmer_id)))
    prices = {r.feed_code: r.price_per_kg for r in rows}
    available = [r.feed_code for r in rows if r.available] or None
    return prices, available or list(ration_svc.feed_library())


def estimated_feed_cost(db: Session, farmer: Farmer, animal: Animal, avg_litres: float, avg_fat: float | None) -> tuple[float, str]:
    """Daily feed cost: the active ration plan if any, else a least-cost estimate."""
    plan = db.scalars(
        select(RationPlan).where(RationPlan.animal_id == animal.id, RationPlan.active.is_(True)).order_by(RationPlan.created_at.desc())
    ).first()
    if plan:
        return plan.daily_cost, "ration_plan"
    prices, available = farmer_prices(db, farmer.id)
    try:
        res = ration_svc.solve(ration_svc.RationInput(
            weight_kg=animal.weight_kg, milk_litres=min(max(avg_litres, 0.0), 40.0),
            fat_pct=avg_fat or DEFAULT_FAT.get(animal.species, 4.0), species=animal.species,
            lactation_number=animal.lactation_number, available_feeds=available, prices=prices,
        ))
        return res["daily_cost"], "estimate"
    except ValueError:
        return 0.0, "unknown"


def summary(db: Session, farmer: Farmer, start: date, end: date) -> dict:
    animals = {a.id: a for a in db.scalars(select(Animal).where(Animal.farmer_id == farmer.id))}
    recs = list(db.scalars(
        select(MilkRecord).where(MilkRecord.animal_id.in_(list(animals) or [-1]), MilkRecord.date >= start, MilkRecord.date <= end)
    ))
    per_animal: dict[int, dict[str, Any]] = defaultdict(lambda: {"litres": 0.0, "income": 0.0, "days": set(), "fat": [], "snf": []})
    per_day: dict[date, dict] = defaultdict(lambda: {"litres": 0.0, "income": 0.0})
    for r in recs:
        a = animals[r.animal_id]
        income = r.litres * milk_rate(farmer, a.species, r.fat_pct, r.snf_pct)
        acc = per_animal[r.animal_id]
        acc["litres"] += r.litres
        acc["income"] += income
        acc["days"].add(r.date)
        if r.fat_pct is not None:
            acc["fat"].append(r.fat_pct)
        if r.snf_pct is not None:
            acc["snf"].append(r.snf_pct)
        per_day[r.date]["litres"] += r.litres
        per_day[r.date]["income"] += income

    n_days = (end - start).days + 1
    rows: list[dict[str, Any]] = []
    total_feed = 0.0
    for aid, a in animals.items():
        if a.status in ("sold", "dead"):
            continue
        pa = per_animal.get(aid)
        litres = pa["litres"] if pa else 0.0
        days_milked = len(pa["days"]) if pa else 0
        avg_l = litres / days_milked if days_milked else 0.0
        avg_fat = sum(pa["fat"]) / len(pa["fat"]) if pa and pa["fat"] else None
        avg_snf = sum(pa["snf"]) / len(pa["snf"]) if pa and pa["snf"] else None
        daily_feed, basis = estimated_feed_cost(db, farmer, a, avg_l, avg_fat)
        feed = daily_feed * n_days
        total_feed += feed
        income = pa["income"] if pa else 0.0
        rows.append({
            "animal_id": aid, "animal_name": a.name, "species": a.species, "status": a.status,
            "litres": round(litres, 1), "avg_litres_per_day": round(avg_l, 2),
            "avg_fat": round(avg_fat, 2) if avg_fat else None, "avg_snf": round(avg_snf, 2) if avg_snf else None,
            "income": round(income, 0), "feed_cost": round(feed, 0), "feed_cost_basis": basis,
            "profit": round(income - feed, 0), "profitable": income - feed > 0,
        })
    rows.sort(key=lambda r: -r["profit"])
    daily_feed_total = total_feed / n_days if n_days else 0.0
    days = []
    d = start
    while d <= end:
        pd = per_day.get(d, {"litres": 0.0, "income": 0.0})
        days.append({"date": d.isoformat(), "litres": round(pd["litres"], 1), "income": round(pd["income"], 0),
                     "feed_cost": round(daily_feed_total, 0)})
        d += timedelta(days=1)
    total_income = sum(r["income"] for r in rows)
    return {
        "start": start.isoformat(), "end": end.isoformat(), "days": n_days,
        "pricing": {"mode": farmer.milk_price_mode, "per_kg_fat": farmer.price_per_kg_fat,
                    "per_kg_snf": farmer.price_per_kg_snf, "flat_per_litre": farmer.flat_price_per_litre},
        "totals": {"litres": round(sum(r["litres"] for r in rows), 1), "income": round(total_income, 0),
                   "feed_cost": round(total_feed, 0), "profit": round(total_income - total_feed, 0)},
        "animals": rows, "daily": days,
    }
