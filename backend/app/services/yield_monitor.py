"""Milk-yield anomaly detection against each animal's own normal, plus forecasting."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Animal, MilkRecord

BASELINE_DAYS = 14
RECENT_DAYS = 2
MIN_BASELINE_POINTS = 7
DROP_THRESHOLD = 0.20
Z_THRESHOLD = -2.5
DAY_FACTOR = 0.85  # each recent day must be below 85 % of baseline


@dataclass
class DropResult:
    flagged: bool
    baseline: float | None = None
    recent: float | None = None
    drop_pct: float | None = None
    z: float | None = None
    days_low: int = 0
    severity: str = "none"
    reason: str = ""

    def to_dict(self) -> dict:
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def daily_totals(records: list[MilkRecord]) -> list[tuple[date, float]]:
    """Daily totals using only complete days (both sessions, when the animal is milked twice)."""
    by_day: dict[date, dict[str, float]] = defaultdict(dict)
    for r in records:
        by_day[r.date][r.session] = r.litres
    if not by_day:
        return []
    two_session_share = sum(1 for v in by_day.values() if len(v) == 2) / len(by_day)
    twice = two_session_share >= 0.7
    out = []
    for d in sorted(by_day):
        sessions = by_day[d]
        if twice and len(sessions) < 2:
            continue
        out.append((d, float(sum(sessions.values()))))
    return out


def detect_drop(series: list[tuple[date, float]], ref_date: date) -> DropResult:
    """Flag a sharp drop in the latest two complete days vs the animal's own 14-day baseline."""
    series = [(d, v) for d, v in series if d <= ref_date]
    if len(series) < RECENT_DAYS + MIN_BASELINE_POINTS:
        return DropResult(False, reason="not_enough_data")
    recent = series[-RECENT_DAYS:]
    if (ref_date - recent[-1][0]).days > 3:
        return DropResult(False, reason="stale_records")
    start = recent[0][0]
    base_vals = [v for d, v in series if start - timedelta(days=BASELINE_DAYS + 2) <= d < start]
    if len(base_vals) < MIN_BASELINE_POINTS:
        return DropResult(False, reason="not_enough_baseline")
    base = float(np.median(base_vals))
    if base <= 0.5:
        return DropResult(False, baseline=base, reason="baseline_too_low")
    mad = float(np.median(np.abs(np.array(base_vals) - base)))
    robust_sd = max(1.4826 * mad, 0.05 * base, 0.3)
    recent_vals = [v for _, v in recent]
    recent_mean = float(np.mean(recent_vals))
    drop = (base - recent_mean) / base
    z = (recent_mean - base) / robust_sd
    days_low = 0
    for _, v in reversed(series):
        if v < DAY_FACTOR * base:
            days_low += 1
        else:
            break
    flagged = drop >= DROP_THRESHOLD and z <= Z_THRESHOLD and all(v < DAY_FACTOR * base for v in recent_vals)
    severity = "none"
    if flagged:
        severity = "high" if drop >= 0.35 else "medium"
    return DropResult(flagged, base, recent_mean, drop, z, days_low, severity, "drop" if flagged else "normal")


def records_for(db: Session, animal_id: int, since: date) -> list[MilkRecord]:
    return list(db.scalars(select(MilkRecord).where(MilkRecord.animal_id == animal_id, MilkRecord.date >= since)))


def check_animal(db: Session, animal: Animal, ref_date: date) -> DropResult:
    recs = records_for(db, animal.id, ref_date - timedelta(days=BASELINE_DAYS + RECENT_DAYS + 10))
    return detect_drop(daily_totals(recs), ref_date)


def check_herd(db: Session, farmer_id: int, ref_date: date) -> list[dict]:
    out = []
    animals = db.scalars(select(Animal).where(Animal.farmer_id == farmer_id, Animal.status == "milking"))
    for a in animals:
        res = check_animal(db, a, ref_date)
        out.append({"animal_id": a.id, "animal_name": a.name, **res.to_dict()})
    return out


# ---------------------------------------------------------------- forecasting
def wood_fit(dim: np.ndarray, y: np.ndarray) -> tuple[float, float, float] | None:
    """Fit Wood's lactation curve y = a * t^b * exp(-c t) by log-linear least squares."""
    mask = (dim > 0) & (y > 0)
    if mask.sum() < 20:
        return None
    t, ly = dim[mask].astype(float), np.log(y[mask])
    x = np.column_stack([np.ones_like(t), np.log(t), -t])
    coef, *_ = np.linalg.lstsq(x, ly, rcond=None)
    a, b, c = float(np.exp(coef[0])), float(coef[1]), float(coef[2])
    if not (0 < a < 200) or c < -0.01:
        return None
    return a, b, c


def holt_forecast(values: list[float], horizon: int, alpha: float = 0.4, beta: float = 0.1) -> list[float]:
    level, trend = values[0], 0.0
    for v in values[1:]:
        prev = level
        level = alpha * v + (1 - alpha) * (level + trend)
        trend = beta * (level - prev) + (1 - beta) * trend
    return [max(0.0, level + (h + 1) * trend) for h in range(horizon)]


def forecast_animal(db: Session, animal: Animal, ref_date: date, horizon: int = 7) -> dict:
    since = animal.last_calving_date or (ref_date - timedelta(days=120))
    series = daily_totals(records_for(db, animal.id, since))
    series = [(d, v) for d, v in series if d <= ref_date]
    if len(series) < 7:
        return {"method": "none", "points": []}
    days = [ref_date + timedelta(days=i + 1) for i in range(horizon)]
    method = "holt"
    preds: list[float]
    if animal.last_calving_date:
        dim = np.array([(d - animal.last_calving_date).days for d, _ in series])
        y = np.array([v for _, v in series])
        fit = wood_fit(dim, y)
        if fit:
            a, b, c = fit
            t = np.array([(d - animal.last_calving_date).days for d in days], dtype=float)
            curve = a * t**b * np.exp(-c * t)
            # anchor the curve to the recent level (recent residual decays over the horizon)
            recent = np.mean([v for _, v in series[-5:]])
            t_recent = np.mean(dim[-5:])
            offset = recent - a * t_recent**b * np.exp(-c * t_recent)
            preds = list(np.maximum(0, curve + offset * np.exp(-np.arange(1, horizon + 1) / 7)))
            method = "wood"
    if method == "holt":
        preds = holt_forecast([v for _, v in series[-30:]], horizon)
    return {"method": method, "points": [{"date": d.isoformat(), "litres": round(float(p), 2)} for d, p in zip(days, preds, strict=True)]}
