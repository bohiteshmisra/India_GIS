"""Background scheduler that keeps live data current (APScheduler, in-process).

Jobs (intervals from .env):
  weather   - Open-Meteo current + forecast + past-30-day rain for scheduled levels
  rainfall  - NASA POWER daily rainfall for scheduled levels
  datagov   - re-pull configured data.gov.in datasets
  rollup    - aggregate child values up the hierarchy (after each data job)
Lower levels (block / GP / village) are fetched on demand when a user opens them.
"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.db import SessionLocal
from app.services import live

log = logging.getLogger("scheduler")
_scheduler: BackgroundScheduler | None = None


def _run(name: str, fn):
    db = SessionLocal()
    try:
        result = fn(db)
        log.info("job %s -> %s", name, result)
    except Exception:  # never let a job kill the scheduler
        log.exception("job %s failed", name)
    finally:
        db.close()


def job_weather():
    levels = get_settings().scheduled_level_list
    _run("weather", lambda db: live.refresh_weather(db, live.units_at_levels(db, levels)))


def job_rainfall():
    levels = get_settings().scheduled_level_list
    _run("rainfall", lambda db: live.refresh_rainfall_nasa(db, live.units_at_levels(db, levels)))


def job_datagov():
    _run("datagov", live.refresh_datagov)
    _run("rollup", live.rollup)


def start() -> BackgroundScheduler | None:
    global _scheduler
    s = get_settings()
    if not s.scheduler_enabled or _scheduler is not None:
        return _scheduler
    sch = BackgroundScheduler(timezone="Asia/Kolkata", job_defaults={"coalesce": True, "max_instances": 1})
    sch.add_job(job_weather, "interval", minutes=s.weather_refresh_minutes, id="weather")
    sch.add_job(job_rainfall, "interval", hours=s.rainfall_refresh_hours, id="rainfall")
    sch.add_job(job_datagov, "interval", hours=s.datagov_refresh_hours, id="datagov")
    sch.start()
    _scheduler = sch
    log.info("scheduler started: %s", [j.id for j in sch.get_jobs()])
    return sch


def stop() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def status() -> list[dict]:
    if not _scheduler:
        return []
    return [{"id": j.id, "next_run": j.next_run_time.isoformat() if j.next_run_time else None}
            for j in _scheduler.get_jobs()]
