"""Live-data jobs: pull from external APIs and store as observations.

Each job is safe to run repeatedly (upserts) and logs an IngestRun row.
"""
import logging
import threading
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connectors import datagov, nasa_power, open_meteo
from app.connectors.base import ConnectorError
from app.models import LEVELS, AdminUnit, Observation
from app.services.catalog import metric_meta
from app.services.repository import (find_unit_by_name, finish_run, is_fresh, start_run,
                                     upsert_obs)

log = logging.getLogger("live")
# Serialises writers inside one process (scheduler + on-demand requests). With several
# processes on PostgreSQL the unique constraint still guarantees one row per key.
WRITE_LOCK = threading.RLock()


# ------------------------------------------------------------------ weather + rain
def store_open_meteo(db: Session, unit: AdminUnit, res: dict) -> int:
    n = 0
    cur = res["current"]
    for m in ("temp_c", "humidity_pct", "wind_kmh", "precip_mm"):
        upsert_obs(db, unit_id=unit.id, parameter="weather", metric=m, period="current",
                   value=cur.get(m), unit=metric_meta("weather", m).get("unit"), source="OPEN_METEO",
                   extra={"observed_at": cur.get("time"), "weather_code": cur.get("weather_code"),
                          "condition": open_meteo.WEATHER_CODES.get(cur.get("weather_code"))})
        n += 1
    today = date.today().isoformat()
    past = [r for r in res["daily"] if r["date"] < today]
    future = [r for r in res["daily"] if r["date"] >= today]
    for r in past:
        upsert_obs(db, unit_id=unit.id, parameter="rainfall", metric="daily_mm", period=r["date"],
                   value=r["precip"], unit="mm", source="OPEN_METEO")
        n += 1
    vals = [r["precip"] for r in past if r["precip"] is not None]
    if vals:
        upsert_obs(db, unit_id=unit.id, parameter="rainfall", metric="last_30d_mm", period="current",
                   value=round(sum(vals[-30:]), 1), unit="mm", source="OPEN_METEO",
                   extra={"from": past[max(0, len(past) - 30)]["date"], "to": past[-1]["date"]})
        n += 1
    for r in future:
        for metric, key in (("forecast_tmax_c", "tmax"), ("forecast_tmin_c", "tmin"),
                            ("forecast_precip_mm", "precip"), ("forecast_precip_prob", "precip_prob")):
            upsert_obs(db, unit_id=unit.id, parameter="weather", metric=metric, period=r["date"],
                       value=r[key], unit=metric_meta("weather", metric).get("unit"), source="OPEN_METEO")
            n += 1
    return n


def refresh_weather(db: Session, units: list[AdminUnit], job: str = "weather") -> dict:
    run = start_run(db, job)
    units = [u for u in units if u.centroid_lat is not None]
    errors, records = [], 0
    try:
        results = open_meteo.fetch_points([(u.centroid_lat, u.centroid_lon) for u in units])
        with WRITE_LOCK:
            for u, res in zip(units, results):
                records += store_open_meteo(db, u, res)
            db.commit()
    except (ConnectorError, IntegrityError) as e:
        db.rollback()
        records = 0
        errors.append(str(e).splitlines()[0])
    run = finish_run(db, run, records, errors)
    return {"job": job, "units": len(units), "records": records, "status": run.status, "errors": errors}


def refresh_rainfall_nasa(db: Session, units: list[AdminUnit], days: int = 30) -> dict:
    run = start_run(db, "rainfall_nasa")
    start, end = nasa_power.default_window(days)
    errors, records = [], 0
    for u in units:
        if u.centroid_lat is None:
            continue
        try:
            rows = nasa_power.fetch_daily(u.centroid_lat, u.centroid_lon, start, end)
            with WRITE_LOCK:
                for r in rows:
                    upsert_obs(db, unit_id=u.id, parameter="rainfall", metric="daily_mm", period=r["date"],
                               value=r["rain_mm"], unit="mm", source="NASA_POWER",
                               extra={"t2m_c": r["t2m_c"], "rh_pct": r["rh_pct"]})
                db.commit()
            records += len(rows)
        except (ConnectorError, IntegrityError) as e:
            db.rollback()
            errors.append(f"{u.name}: {str(e).splitlines()[0]}")
    run = finish_run(db, run, records, errors)
    return {"job": "rainfall_nasa", "units": len(units), "records": records, "status": run.status,
            "errors": errors[:5]}


def ensure_live_weather(db: Session, units: list[AdminUnit]) -> dict | None:
    """Fetch weather for units whose cached value is older than LIVE_CACHE_MINUTES."""
    mins = get_settings().live_cache_minutes

    def stale_units():
        return [u for u in units if u.centroid_lat is not None
                and not is_fresh(db, u.id, "weather", "temp_c", mins, source="OPEN_METEO")]

    if not stale_units():
        return None
    with WRITE_LOCK:  # another request may have just fetched the same units
        db.expire_all()
        stale = stale_units()
        if not stale:
            return None
        return refresh_weather(db, stale, job="weather_on_demand")


# ------------------------------------------------------------------ data.gov.in
def refresh_datagov(db: Session, only_key: str | None = None) -> dict:
    run = start_run(db, "datagov")
    errors, records, unmatched = [], 0, set()
    for ds in datagov.load_datasets():
        if only_key and ds.get("key") != only_key:
            continue
        if "PUT-RESOURCE-ID" in ds.get("resource_id", ""):
            errors.append(f"{ds.get('key')}: resource_id not configured")
            continue
        try:
            recs = datagov.fetch_records(ds["resource_id"], ds.get("filters"))
        except ConnectorError as e:
            errors.append(f"{ds.get('key')}: {e}")
            continue
        cache: dict[tuple, AdminUnit | None] = {}
        for rec in recs:
            for row in datagov.map_record(rec, ds):
                level = ds["level"]
                name = row["name"] or (row["district"] if level == "district" else row["state"])
                key = (level, row["state"], row["district"], name)
                if key not in cache:
                    cache[key] = find_unit_by_name(db, level, name or "", row["state"], row["district"])
                unit = cache[key]
                if unit is None:
                    unmatched.add(f"{row['state']}/{name}")
                    continue
                upsert_obs(db, unit_id=unit.id, parameter=ds["parameter"], metric=row["metric"],
                           period=row["period"], value=row["value"], unit=row["unit"],
                           dimension=row["dimension"], source="DATAGOV", extra={"dataset": ds.get("key")})
                records += 1
        db.commit()
    if unmatched:
        errors.append(f"{len(unmatched)} unmatched names e.g. {sorted(unmatched)[:5]}")
    run = finish_run(db, run, records, errors)
    return {"job": "datagov", "records": records, "status": run.status, "errors": errors}


# ------------------------------------------------------------------ roll-up
def rollup(db: Session) -> dict:
    """Derive parent values from children (bottom-up: village -> gp -> block -> district -> state)
    for metrics whose catalogue 'agg' is sum or mean. Never overwrites direct-source values."""
    run = start_run(db, "rollup")
    records = 0
    for child_level, parent_level in zip(reversed(LEVELS[1:]), reversed(LEVELS[:-1])):
        rows = db.execute(
            select(AdminUnit.parent_id, Observation.parameter, Observation.metric, Observation.dimension,
                   Observation.period, Observation.value, Observation.unit, Observation.source)
            .join(Observation, Observation.unit_id == AdminUnit.id)
            .where(AdminUnit.level == child_level, AdminUnit.parent_id.is_not(None))
        ).all()
        # choose one value per child-unit key: prefer non-ROLLUP
        groups: dict[tuple, list[float]] = defaultdict(list)
        units_of: dict[tuple, str | None] = {}
        for pid, par, met, dim, per, val, unit, src in rows:
            agg = metric_meta(par, met).get("agg", "none")
            if agg == "none" or val is None:
                continue
            groups[(pid, par, met, dim, per, agg)].append(val)
            units_of[(pid, par, met, dim, per, agg)] = unit
        direct = {(o.unit_id, o.parameter, o.metric, o.dimension, o.period) for o in db.scalars(
            select(Observation).join(AdminUnit, AdminUnit.id == Observation.unit_id)
            .where(AdminUnit.level == parent_level, Observation.source != "ROLLUP"))}
        for (pid, par, met, dim, per, agg), vals in groups.items():
            if (pid, par, met, dim, per) in direct:
                continue
            v = sum(vals) if agg == "sum" else sum(vals) / len(vals)
            upsert_obs(db, unit_id=pid, parameter=par, metric=met, period=per, dimension=dim,
                       value=round(v, 3), unit=units_of[(pid, par, met, dim, per, agg)], source="ROLLUP",
                       extra={"children": len(vals)})
            records += 1
        db.commit()
    run = finish_run(db, run, records, [])
    return {"job": "rollup", "records": records, "status": run.status}


def units_at_levels(db: Session, levels: list[str]) -> list[AdminUnit]:
    return list(db.scalars(select(AdminUnit).where(AdminUnit.level.in_(levels))))


def purge_old_forecasts(db: Session, keep_days: int = 400) -> None:
    cutoff = (date.today() - timedelta(days=keep_days)).isoformat()
    db.query(Observation).filter(Observation.metric == "daily_mm", Observation.period < cutoff).delete()
    db.commit()
