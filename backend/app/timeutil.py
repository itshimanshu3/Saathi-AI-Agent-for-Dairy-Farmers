"""Local-time helpers (the farm's day starts in IST, not UTC)."""

from __future__ import annotations

from datetime import date, datetime

from app.config import get_settings

_override_today: date | None = None


def today() -> date:
    """Today's date in the configured timezone (overridable in tests/evaluations)."""
    if _override_today is not None:
        return _override_today
    return datetime.now(get_settings().tz).date()


def now_local() -> datetime:
    return datetime.now(get_settings().tz)


def set_today(d: date | None) -> None:
    global _override_today
    _override_today = d


def local_date(moment: datetime) -> date:
    """Calendar date of a stored (UTC) timestamp in the farm's timezone."""
    if moment.tzinfo is None:
        return moment.date()
    return moment.astimezone(get_settings().tz).date()
