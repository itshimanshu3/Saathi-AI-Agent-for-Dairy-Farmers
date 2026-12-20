"""Daily scheduler (APScheduler): morning digest for every farmer at 06:00 IST."""

from __future__ import annotations

import logging

from app.config import get_settings

log = logging.getLogger(__name__)
_scheduler = None
JOB_ID = "morning_digest"


def morning_job() -> list[dict]:
    from app.agent.digest import run_all
    from app.db import SessionLocal
    from app.timeutil import today

    res = run_all(SessionLocal, today())
    log.info("morning digest sent: %s", [(r.get("farmer_id"), r.get("skipped"), r.get("error")) for r in res])
    return res


def start() -> None:
    global _scheduler
    s = get_settings()
    if not s.scheduler_enabled or _scheduler is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    _scheduler = BackgroundScheduler(timezone=s.tz)
    _scheduler.add_job(morning_job, CronTrigger(hour=s.morning_digest_hour, minute=s.morning_digest_minute, timezone=s.tz),
                       id=JOB_ID, replace_existing=True, misfire_grace_time=3 * 3600, coalesce=True)
    _scheduler.start()
    log.info("scheduler started: digest at %02d:%02d %s", s.morning_digest_hour, s.morning_digest_minute, s.timezone)


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def scheduler_status() -> dict:
    s = get_settings()
    job = _scheduler.get_job(JOB_ID) if _scheduler else None
    return {"enabled": s.scheduler_enabled, "running": _scheduler is not None,
            "next_run": job.next_run_time.isoformat() if job and job.next_run_time else None,
            "digest_time": f"{s.morning_digest_hour:02d}:{s.morning_digest_minute:02d} {s.timezone}"}
