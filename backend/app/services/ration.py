"""Least-cost balanced ration (code does the maths; the agent only explains the result).

Requirements use NRC-1989-style formulas that are widely used in Indian extension work:

* Dry-matter intake (NRC 2001, without the early-lactation correction):
  ``DMI = 0.372 * FCM + 0.0968 * BW^0.75`` (kg/day), FCM = 4 % fat-corrected milk.
* Maintenance: TDN = 0.035 * BW^0.75 kg, CP = 3.56 * BW^0.75 g (≈ 3.13 kg TDN, 318 g CP at 400 kg).
* Milk: TDN per kg = 0.142 + 0.045 * fat% ; CP per kg = 44.5 + 11.3 * fat% g.
* Last two months of pregnancy: +1.0 kg TDN, +250 g CP.  First lactation: +20 % maintenance.

The linear programme minimises cost subject to DM, CP and TDN targets, at least 50 % of
the DM from roughage, some green fodder when available, and per-feed maximums.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from scipy.optimize import linprog

from app.config import DATA_DIR


@lru_cache
def load_feeds() -> dict:
    with open(DATA_DIR / "feeds.json", encoding="utf-8") as fh:
        return json.load(fh)


def feed_library() -> dict[str, dict]:
    return {f["code"]: f for f in load_feeds()["feeds"]}


@dataclass
class RationInput:
    weight_kg: float
    milk_litres: float
    fat_pct: float = 4.0
    species: str = "cow"
    months_pregnant: float = 0.0
    lactation_number: int = 2
    available_feeds: list[str] | None = None  # feed codes; None = all
    prices: dict[str, float] | None = None  # overrides price_per_kg


@dataclass
class Requirements:
    dmi_kg: float
    tdn_kg: float
    cp_kg: float

    def to_dict(self) -> dict:
        return {"dmi_kg": round(self.dmi_kg, 2), "tdn_kg": round(self.tdn_kg, 2), "cp_kg": round(self.cp_kg, 3)}


def validate_input(inp: RationInput) -> list[str]:
    errs = []
    if not 100 <= inp.weight_kg <= 900:
        errs.append("weight_kg must be between 100 and 900")
    if not 0 <= inp.milk_litres <= 40:
        errs.append("milk_litres must be between 0 and 40")
    if not 2.0 <= inp.fat_pct <= 12.0:
        errs.append("fat_pct must be between 2 and 12")
    if not 0 <= inp.months_pregnant <= 11:
        errs.append("months_pregnant must be between 0 and 11")
    return errs


def requirements(inp: RationInput) -> Requirements:
    bw75 = inp.weight_kg ** 0.75
    milk_kg = inp.milk_litres * 1.03
    fcm = 0.4 * milk_kg + 15 * milk_kg * inp.fat_pct / 100
    dmi = 0.372 * fcm + 0.0968 * bw75
    if inp.species == "buffalo":
        dmi *= 1.05  # buffaloes eat slightly more roughage per kg BW
    maint_factor = 1.2 if inp.lactation_number <= 1 else 1.0
    tdn = 0.035 * bw75 * maint_factor + milk_kg * (0.142 + 0.045 * inp.fat_pct)
    cp_g = 3.56 * bw75 * maint_factor + milk_kg * (44.5 + 11.3 * inp.fat_pct)
    late_preg = 7 if inp.species == "cow" else 8
    if inp.months_pregnant >= late_preg:
        tdn += 1.0
        cp_g += 250
        dmi = max(dmi, 0.022 * inp.weight_kg)
    # Tropical roughage-based diets: keep DMI within 2.0-3.5 % of body weight.
    dmi = float(np.clip(dmi, 0.020 * inp.weight_kg, 0.035 * inp.weight_kg))
    return Requirements(dmi_kg=dmi, tdn_kg=tdn, cp_kg=cp_g / 1000)


def supplements(inp: RationInput) -> list[dict]:
    out = []
    for s in load_feeds()["supplements"]:
        grams = min(s["grams_max"], s["grams_base"] + s["grams_per_5l_milk"] * inp.milk_litres / 5)
        out.append({"code": s["code"], "name_en": s["name_en"], "name_hi": s["name_hi"], "grams": round(grams), "cost": round(grams / 1000 * s["price_per_kg"], 2)})
    return out


def solve(inp: RationInput) -> dict:
    """Return the least-cost ration plan as a JSON-serialisable dict."""
    errors = validate_input(inp)
    if errors:
        raise ValueError("; ".join(errors))
    lib = feed_library()
    codes = [c for c in (inp.available_feeds or list(lib)) if c in lib]
    if not codes:
        raise ValueError("No known feeds available")
    feeds = [dict(lib[c]) for c in codes]
    for f in feeds:
        if inp.prices and f["code"] in inp.prices:
            f["price_per_kg"] = float(inp.prices[f["code"]])
    req = requirements(inp)

    dm = np.array([f["dm_pct"] / 100 for f in feeds])
    cp = dm * np.array([f["cp_pct"] / 100 for f in feeds])
    tdn = dm * np.array([f["tdn_pct"] / 100 for f in feeds])
    rough = np.array([1.0 if f["type"] in ("green", "dry") else 0.0 for f in feeds])
    green = np.array([1.0 if f["type"] == "green" else 0.0 for f in feeds])
    cost = np.array([f["price_per_kg"] for f in feeds])
    upper = [f.get("max_kg", 50) for f in feeds]

    def attempt(tdn_slack: float, dm_low: float, dm_high: float, need_green: bool) -> Any:
        rows = [
            (-cp, -req.cp_kg),                          # CP >= requirement
            (-tdn, -req.tdn_kg),                        # TDN >= requirement
            (tdn, req.tdn_kg * tdn_slack),              # avoid gross overfeeding
            (-dm, -req.dmi_kg * dm_low),                # dry matter within intake band
            (dm, req.dmi_kg * dm_high),
            (0.5 * dm - rough * dm, 0.0),               # roughage >= 50 % of DM
        ]
        if need_green:
            rows.append((0.10 * dm - green * dm, 0.0))  # >= 10 % DM from green fodder
        a_ub = np.array([r[0] for r in rows])
        b_ub = np.array([r[1] for r in rows])
        bounds = [(0, ub) for ub in upper]
        return linprog(cost, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")

    has_green = bool(green.any())
    relaxed = False
    res = attempt(1.20, 0.95, 1.05, has_green)
    if not res.success:
        relaxed = True
        res = attempt(1.60, 0.85, 1.20, False)
    if not res.success:
        return {"feasible": False, "requirements": req.to_dict(), "items": [], "supplements": supplements(inp),
                "daily_cost": 0.0, "message": "available_feeds_insufficient", "relaxed": True}

    x = np.round(res.x, 2)
    items = []
    for f, kg in zip(feeds, x, strict=True):
        if kg >= 0.05:
            items.append({"code": f["code"], "name_en": f["name_en"], "name_hi": f["name_hi"], "type": f["type"], "kg_as_fed": float(kg),
                          "cost": round(float(kg * f["price_per_kg"]), 2)})
    sup = supplements(inp)
    supplied = {"dm_kg": float(dm @ x), "cp_kg": float(cp @ x), "tdn_kg": float(tdn @ x)}
    total_cost = round(sum(i["cost"] for i in items) + sum(s["cost"] for s in sup), 2)
    concentrate_kg = sum(i["kg_as_fed"] for i in items if i["type"] == "concentrate")
    return {
        "feasible": True,
        "relaxed": relaxed,
        "requirements": req.to_dict(),
        "supplied": {k: round(v, 3) for k, v in supplied.items()},
        "balance": {
            "cp_pct_of_req": round(100 * supplied["cp_kg"] / req.cp_kg, 1),
            "tdn_pct_of_req": round(100 * supplied["tdn_kg"] / req.tdn_kg, 1),
            "roughage_dm_pct": round(100 * float((rough * dm) @ x) / max(supplied["dm_kg"], 1e-6), 1),
        },
        "items": sorted(items, key=lambda i: -i["kg_as_fed"]),
        "supplements": sup,
        "concentrate_kg": round(concentrate_kg, 2),
        "daily_cost": total_cost,
        "cost_per_litre": round(total_cost / inp.milk_litres, 2) if inp.milk_litres > 0 else None,
    }
