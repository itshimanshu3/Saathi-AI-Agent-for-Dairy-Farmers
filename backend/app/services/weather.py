"""Weather forecast and heat-stress (THI) assessment.

Providers:
* ``open-meteo`` - free API, no key (https://open-meteo.com).
* ``mock`` - deterministic seasonal climatology for central India, clearly labelled as mock.
``auto`` tries Open-Meteo and falls back to mock on any network error.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections import defaultdict
from datetime import date, timedelta

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

# Afternoon max temperature (°C) and afternoon relative humidity (%) by month, central India.
_CLIMATE: dict[int, tuple[float, float]] = {1: (27, 38), 2: (30, 32), 3: (35, 25), 4: (39, 22), 5: (41, 24), 6: (36, 50),
            7: (29, 80), 8: (28, 84), 9: (30, 76), 10: (31, 55), 11: (29, 42), 12: (26, 38)}

_cache: dict[tuple, tuple[float, dict]] = {}
_last_error: str | None = None
_CACHE_TTL_S = 3600


def thi(temp_c: float, rh_pct: float) -> float:
    """Temperature-Humidity Index (NRC 1971 form used widely for dairy cattle)."""
    return (1.8 * temp_c + 32) - (0.55 - 0.0055 * rh_pct) * (1.8 * temp_c - 26)


def stress_level(thi_value: float) -> str:
    if thi_value >= 89:
        return "severe"
    if thi_value >= 79:
        return "moderate"
    if thi_value >= 72:
        return "mild"
    return "none"


def _jitter(key: str, spread: float) -> float:
    h = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return (h - 0.5) * 2 * spread


def mock_forecast(lat: float, lon: float, start: date, days: int = 3, scenario: str = "seasonal") -> dict:
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        tmax, rh = _CLIMATE[d.month]
        tmax += _jitter(f"t{d.isoformat()}{lat:.1f}", 1.5)
        rh = min(95.0, max(10.0, rh + _jitter(f"h{d.isoformat()}{lon:.1f}", 6)))
        if scenario == "heatwave":
            tmax, rh = max(tmax, 35.0) + 5.5, max(rh, 55.0)
        tmin = tmax - (13 if rh < 50 else 8)
        out.append(_day(d, tmax, tmin, rh))
    return {"provider": "mock", "is_mock": True, "scenario": scenario, "days": out}


def _day(d: date, tmax: float, tmin: float, rh_at_tmax: float) -> dict:
    t = thi(tmax, rh_at_tmax)
    return {"date": d.isoformat(), "temp_max_c": round(tmax, 1), "temp_min_c": round(tmin, 1),
            "humidity_pct": round(rh_at_tmax), "thi": round(t, 1), "stress": stress_level(t)}


def open_meteo_forecast(lat: float, lon: float, days: int = 3) -> dict:
    s = get_settings()
    params: dict[str, str | int | float] = {"latitude": lat, "longitude": lon, "hourly": "temperature_2m,relative_humidity_2m",
              "forecast_days": days, "timezone": s.timezone}
    resp = httpx.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=s.weather_timeout_s)
    resp.raise_for_status()
    hourly = resp.json()["hourly"]
    per_day: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for ts, t, h in zip(hourly["time"], hourly["temperature_2m"], hourly["relative_humidity_2m"], strict=False):
        if t is not None and h is not None:
            per_day[ts[:10]].append((float(t), float(h)))
    out = []
    for dstr in sorted(per_day)[:days]:
        vals = per_day[dstr]
        worst = max(vals, key=lambda th: thi(*th))
        tmax = max(t for t, _ in vals)
        tmin = min(t for t, _ in vals)
        day = _day(date.fromisoformat(dstr), tmax, tmin, worst[1])
        day["thi"] = round(thi(*worst), 1)
        day["stress"] = stress_level(day["thi"])
        out.append(day)
    return {"provider": "open-meteo", "is_mock": False, "days": out}


def forecast(lat: float | None, lon: float | None, start: date, scenario: str = "seasonal", days: int = 3) -> dict:
    global _last_error
    lat = 21.90 if lat is None else lat  # default: Betul, MP
    lon = 77.90 if lon is None else lon
    provider = get_settings().weather_provider
    if scenario == "heatwave":
        provider = "mock"  # explicit demo scenario always uses the mock provider
    key = (round(lat, 2), round(lon, 2), start, days, provider, scenario)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < _CACHE_TTL_S:
        return hit[1]
    result: dict
    if provider in ("auto", "open-meteo"):
        try:
            result = open_meteo_forecast(lat, lon, days)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            if provider == "open-meteo":
                log.warning("Open-Meteo failed: %s", exc)
            _last_error = f"{type(exc).__name__}: {str(exc)[:160]}"
            result = mock_forecast(lat, lon, start, days, scenario)
            result["fallback_reason"] = f"open-meteo unavailable: {type(exc).__name__}"
    else:
        result = mock_forecast(lat, lon, start, days, scenario)
    _cache[key] = (time.time(), result)
    return result


def heat_stress_assessment(fc: dict) -> dict:
    days = fc.get("days", [])
    worst = max(days, key=lambda d: d["thi"]) if days else None
    level = worst["stress"] if worst else "none"
    return {"level": level, "worst_day": worst, "alert": level in ("moderate", "severe"),
            "advice_keys": ["shade", "water", "bath", "feed_timing"] if level != "none" else []}


def last_error() -> str | None:
    """Last live-provider failure (shown on the status page)."""
    return _last_error
