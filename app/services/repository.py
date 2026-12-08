"""Read/write helpers for admin units and observations (database-portable)."""
import re
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LEVELS, AdminUnit, IngestRun, Observation, utcnow
from app.services.geo import geometry_stats


def norm_name(s: str | None) -> str:
    """Normalise place names for matching across sources ('Bara Banki' == 'Barabanki')."""
    if not s:
        return ""
    s = s.lower().replace("&", "and")
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


# ---------------------------------------------------------------- admin units
def upsert_unit(db: Session, *, level: str, code: str, name: str, parent: AdminUnit | None = None,
                geometry: dict | None = None, source: str = "LGD", census_code: str | None = None,
                name_local: str | None = None, lat: float | None = None, lon: float | None = None) -> AdminUnit:
    if level not in LEVELS:
        raise ValueError(f"unknown level {level}")
    unit = db.scalar(select(AdminUnit).where(AdminUnit.level == level, AdminUnit.code == str(code)))
    if unit is None:
        unit = AdminUnit(level=level, code=str(code), name=name)
        db.add(unit)
    unit.name = name
    unit.source = source
    if census_code:
        unit.census_code = census_code
    if name_local:
        unit.name_local = name_local
    if parent is not None:
        unit.parent_id = parent.id
        unit.state_name = parent.name if parent.level == "state" else parent.state_name
        unit.district_name = (parent.name if parent.level == "district" else parent.district_name)
    if level == "state":
        unit.state_name = name
    if level == "district":
        unit.district_name = name
    if geometry:
        unit.geometry = geometry
        for k, v in geometry_stats(geometry).items():
            setattr(unit, k, v)
    elif lat is not None and lon is not None:
        unit.centroid_lat, unit.centroid_lon = lat, lon
    db.flush()
    return unit


def breadcrumb(db: Session, unit: AdminUnit) -> list[dict]:
    trail, cur = [], unit
    while cur is not None:
        trail.append({"id": cur.id, "level": cur.level, "name": cur.name, "code": cur.code})
        cur = db.get(AdminUnit, cur.parent_id) if cur.parent_id else None
    return list(reversed(trail))


def find_unit_by_name(db: Session, level: str, name: str, state_name: str | None = None,
                      district_name: str | None = None) -> AdminUnit | None:
    target = norm_name(name)
    q = select(AdminUnit).where(AdminUnit.level == level)
    candidates = db.scalars(q).all()
    matches = [u for u in candidates if norm_name(u.name) == target]
    if state_name:
        s = norm_name(state_name)
        matches = [u for u in matches if norm_name(u.state_name) == s] or matches
    if district_name and level not in ("state", "district"):
        d = norm_name(district_name)
        matches = [u for u in matches if norm_name(u.district_name) == d] or matches
    return matches[0] if matches else None


# ---------------------------------------------------------------- observations
def upsert_obs(db: Session, *, unit_id: int, parameter: str, metric: str, period: str,
               value: float | None, source: str, unit: str | None = None,
               dimension: str = "", extra: dict | None = None) -> None:
    obs = db.scalar(select(Observation).where(
        Observation.unit_id == unit_id, Observation.parameter == parameter,
        Observation.metric == metric, Observation.dimension == (dimension or ""),
        Observation.period == str(period), Observation.source == source))
    if obs is None:
        obs = Observation(unit_id=unit_id, parameter=parameter, metric=metric,
                          dimension=dimension or "", period=str(period), source=source)
        db.add(obs)
    obs.value = None if value is None else float(value)
    obs.unit = unit
    obs.extra = extra
    obs.fetched_at = utcnow()


def latest_values(db: Session, unit_ids: list[int], parameter: str, metric: str,
                  period: str | None = None, dimension: str = "") -> dict[int, dict]:
    """Return {unit_id: {value, period, source, fetched_at}} - newest period per unit,
    preferring direct sources over ROLLUP when both exist for the same period."""
    if not unit_ids:
        return {}
    q = select(Observation).where(Observation.unit_id.in_(unit_ids),
                                  Observation.parameter == parameter,
                                  Observation.metric == metric,
                                  Observation.dimension == (dimension or ""))
    if period:
        q = q.where(Observation.period == period)
    out: dict[int, dict] = {}
    for o in db.scalars(q):
        key = (o.period, 0 if o.source == "ROLLUP" else 1, o.fetched_at or datetime.min)
        cur = out.get(o.unit_id)
        if cur is None or key > cur["_key"]:
            out[o.unit_id] = {"value": o.value, "period": o.period, "source": o.source, "unit": o.unit,
                              "fetched_at": o.fetched_at.isoformat() if o.fetched_at else None, "_key": key}
    for v in out.values():
        v.pop("_key", None)
    return out


def available_periods(db: Session, parameter: str, metric: str, level: str | None = None,
                      dimension: str = "") -> list[str]:
    q = select(Observation.period).where(Observation.parameter == parameter, Observation.metric == metric,
                                         Observation.dimension == (dimension or "")).distinct()
    if level:
        q = q.join(AdminUnit, AdminUnit.id == Observation.unit_id).where(AdminUnit.level == level)
    return sorted({p for p in db.scalars(q)}, reverse=True)


def available_dimensions(db: Session, parameter: str) -> list[str]:
    q = select(Observation.dimension).where(Observation.parameter == parameter,
                                            Observation.dimension != "").distinct()
    return sorted(db.scalars(q))


def is_fresh(db: Session, unit_id: int, parameter: str, metric: str, minutes: int, source: str | None = None) -> bool:
    q = select(func.max(Observation.fetched_at)).where(Observation.unit_id == unit_id,
                                                       Observation.parameter == parameter,
                                                       Observation.metric == metric)
    if source:
        q = q.where(Observation.source == source)
    ts = db.scalar(q)
    return bool(ts and ts > utcnow() - timedelta(minutes=minutes))


# ---------------------------------------------------------------- ingest log
def start_run(db: Session, job: str) -> IngestRun:
    run = IngestRun(job=job)
    db.add(run)
    db.commit()
    return run


def finish_run(db: Session, run: IngestRun, records: int, errors: list[str]) -> IngestRun:
    run.finished_at = utcnow()
    run.records = records
    run.status = "ok" if not errors else ("partial" if records else "failed")
    run.message = "; ".join(errors[:20]) if errors else None
    db.commit()
    return run
