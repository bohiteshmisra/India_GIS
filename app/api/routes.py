"""REST API v1. Full reference: docs/India_GIS_Portal_Approach_and_API.docx and /docs (Swagger)."""
import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import LEVEL_LABELS, LEVELS, AdminUnit, IngestRun, Observation
from app.services import live, scheduler
from app.services.catalog import PARAMETERS, SOURCES, metric_meta
from app.services.geo import contains, simplify, tolerance_for_level
from app.services.repository import (available_dimensions, available_periods, breadcrumb,
                                     latest_values, upsert_obs, upsert_unit)

router = APIRouter(prefix="/api/v1")


def require_key(x_api_key: str = Header(default="")):
    if x_api_key != get_settings().admin_api_key:
        raise HTTPException(401, "invalid or missing X-API-Key")


def unit_dict(u: AdminUnit, with_geom: bool = False) -> dict:
    d = {"id": u.id, "level": u.level, "level_label": LEVEL_LABELS.get(u.level), "code": u.code,
         "census_code": u.census_code, "name": u.name, "name_local": u.name_local, "parent_id": u.parent_id,
         "state": u.state_name, "district": u.district_name, "lat": u.centroid_lat, "lon": u.centroid_lon,
         "bbox": [u.min_lon, u.min_lat, u.max_lon, u.max_lat] if u.min_lon is not None else None,
         "area_sq_km": u.area_sq_km, "source": u.source}
    if with_geom:
        d["geometry"] = u.geometry
    return d


def _get_unit(db: Session, unit_id: int) -> AdminUnit:
    u = db.get(AdminUnit, unit_id)
    if not u:
        raise HTTPException(404, "unit not found")
    return u


# ------------------------------------------------------------------ meta
@router.get("/health", tags=["meta"])
def health(db: Session = Depends(get_db)):
    return {"status": "ok", "units": db.scalar(select(func.count(AdminUnit.id))),
            "observations": db.scalar(select(func.count(Observation.id))), "scheduler": scheduler.status()}


@router.get("/meta", tags=["meta"])
def meta(db: Session = Depends(get_db)):
    s = get_settings()
    counts = dict(db.execute(select(AdminUnit.level, func.count()).group_by(AdminUnit.level)).all())
    return {"app": s.app_name,
            "levels": [{"key": lv, "label": LEVEL_LABELS[lv], "count": counts.get(lv, 0)} for lv in LEVELS],
            "parameters": PARAMETERS, "sources": SOURCES,
            "dimensions": {p: available_dimensions(db, p) for p in PARAMETERS if PARAMETERS[p].get("dimension_label")},
            "wms": {"url": s.wms_overlay_url, "layers": s.wms_overlay_layers, "name": s.wms_overlay_name}
            if s.wms_overlay_url else None}


@router.get("/periods", tags=["meta"])
def periods(parameter: str, metric: str, level: str | None = None, dimension: str = "",
            db: Session = Depends(get_db)):
    return available_periods(db, parameter, metric, level, dimension)


# ------------------------------------------------------------------ admin units
@router.get("/units", tags=["units"])
def list_units(level: str | None = None, parent_id: int | None = None, q: str | None = None,
               limit: int = Query(500, le=5000), offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(AdminUnit)
    if level:
        stmt = stmt.where(AdminUnit.level == level)
    if parent_id is not None:
        stmt = stmt.where(AdminUnit.parent_id == parent_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(AdminUnit.name.ilike(like), AdminUnit.code == q, AdminUnit.census_code == q))
    stmt = stmt.order_by(AdminUnit.name).offset(offset).limit(limit)
    return [unit_dict(u) for u in db.scalars(stmt)]


@router.get("/units/by-code/{level}/{code}", tags=["units"])
def unit_by_code(level: str, code: str, db: Session = Depends(get_db)):
    u = db.scalar(select(AdminUnit).where(AdminUnit.level == level, AdminUnit.code == code))
    if not u:
        raise HTTPException(404, "unit not found")
    return unit_detail(u.id, db=db)


@router.get("/units/{unit_id}", tags=["units"])
def unit_detail(unit_id: int, geometry: bool = False, db: Session = Depends(get_db)):
    u = _get_unit(db, unit_id)
    d = unit_dict(u, with_geom=geometry)
    d["breadcrumb"] = breadcrumb(db, u)
    d["children_count"] = db.scalar(select(func.count()).where(AdminUnit.parent_id == u.id))
    idx = LEVELS.index(u.level)
    d["child_level"] = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    return d


@router.get("/units/{unit_id}/children", tags=["units"])
def unit_children(unit_id: int, db: Session = Depends(get_db)):
    return [unit_dict(c) for c in db.scalars(select(AdminUnit).where(AdminUnit.parent_id == unit_id)
                                              .order_by(AdminUnit.name))]


@router.get("/locate", tags=["units"])
def locate(lat: float, lon: float, db: Session = Depends(get_db)):
    """Reverse geocode a point to the admin hierarchy (state -> village) containing it."""
    found, parent_id = [], None
    for lv in LEVELS:
        stmt = select(AdminUnit).where(AdminUnit.level == lv, AdminUnit.min_lon <= lon, AdminUnit.max_lon >= lon,
                                       AdminUnit.min_lat <= lat, AdminUnit.max_lat >= lat)
        if parent_id is not None:
            stmt = stmt.where(AdminUnit.parent_id == parent_id)
        hit = next((u for u in db.scalars(stmt) if contains(u.geometry, lat, lon)), None)
        if not hit:
            break
        found.append(unit_dict(hit))
        parent_id = hit.id
    return found


# ------------------------------------------------------------------ map layer
@router.get("/geojson", tags=["map"])
def geojson(level: str = "state", parent_id: int | None = None, parameter: str | None = None,
            metric: str | None = None, period: str | None = None, dimension: str = "",
            simplify_tolerance: float | None = None, live_refresh: bool = True,
            db: Session = Depends(get_db)):
    """FeatureCollection of units at `level` (optionally inside `parent_id`), each feature
    carrying the selected parameter/metric value - ready for a choropleth."""
    if level not in LEVELS:
        raise HTTPException(400, f"level must be one of {LEVELS}")
    stmt = select(AdminUnit).where(AdminUnit.level == level)
    if parent_id is not None:
        stmt = stmt.where(AdminUnit.parent_id == parent_id)
    units = list(db.scalars(stmt.order_by(AdminUnit.name)))
    if len(units) > 5000:
        raise HTTPException(413, "too many features - pass parent_id to narrow the area")
    live_info = None
    if parameter == "weather" and live_refresh and units:
        live_info = live.ensure_live_weather(db, units)
    values = latest_values(db, [u.id for u in units], parameter, metric, period, dimension) if parameter and metric else {}
    tol = tolerance_for_level(level) if simplify_tolerance is None else simplify_tolerance
    feats = []
    for u in units:
        v = values.get(u.id, {})
        geom = simplify(u.geometry, tol) if u.geometry else (
            {"type": "Point", "coordinates": [u.centroid_lon, u.centroid_lat]} if u.centroid_lat is not None else None)
        feats.append({"type": "Feature", "id": u.id, "geometry": geom,
                      "properties": {"id": u.id, "name": u.name, "code": u.code, "level": u.level,
                                     "value": v.get("value"), "period": v.get("period"),
                                     "source": v.get("source"), "fetched_at": v.get("fetched_at")}})
    nums = [f["properties"]["value"] for f in feats if f["properties"]["value"] is not None]
    meta_ = metric_meta(parameter or "", metric or "")
    return {"type": "FeatureCollection", "features": feats,
            "meta": {"level": level, "parent_id": parent_id, "parameter": parameter, "metric": metric,
                     "label": meta_.get("label"), "unit": meta_.get("unit"), "period": period,
                     "dimension": dimension, "min": min(nums) if nums else None, "max": max(nums) if nums else None,
                     "count_with_value": len(nums), "live_refresh": live_info}}


# ------------------------------------------------------------------ data
@router.get("/data/{unit_id}/summary", tags=["data"])
def data_summary(unit_id: int, db: Session = Depends(get_db)):
    """Latest value of every parameter/metric (and crop dimension) for one unit."""
    _get_unit(db, unit_id)
    rows = db.scalars(select(Observation).where(Observation.unit_id == unit_id)).all()
    best: dict[tuple, Observation] = {}
    for o in rows:
        if o.parameter == "weather" and o.period != "current":
            continue
        if o.metric == "daily_mm":
            continue
        k = (o.parameter, o.metric, o.dimension)
        cur = best.get(k)
        rank = (o.period, o.source != "ROLLUP")
        if cur is None or rank > (cur.period, cur.source != "ROLLUP"):
            best[k] = o
    out: dict[str, list] = {}
    for (p, m, dim), o in sorted(best.items()):
        out.setdefault(p, []).append({"metric": m, "label": metric_meta(p, m).get("label", m), "dimension": dim,
                                      "value": o.value, "unit": o.unit, "period": o.period, "source": o.source,
                                      "fetched_at": o.fetched_at.isoformat() if o.fetched_at else None,
                                      "extra": o.extra})
    return out


@router.get("/data/{unit_id}/timeseries", tags=["data"])
def timeseries(unit_id: int, parameter: str, metric: str, dimension: str = "", source: str | None = None,
               start: str | None = None, end: str | None = None, db: Session = Depends(get_db)):
    _get_unit(db, unit_id)
    stmt = select(Observation).where(Observation.unit_id == unit_id, Observation.parameter == parameter,
                                     Observation.metric == metric, Observation.dimension == dimension,
                                     Observation.period != "current")
    if source:
        stmt = stmt.where(Observation.source == source)
    if start:
        stmt = stmt.where(Observation.period >= start)
    if end:
        stmt = stmt.where(Observation.period <= end)
    return [{"period": o.period, "value": o.value, "unit": o.unit, "source": o.source}
            for o in db.scalars(stmt.order_by(Observation.period, Observation.source))]


@router.get("/compare", tags=["data"])
def compare(level: str, parameter: str, metric: str, parent_id: int | None = None, period: str | None = None,
            dimension: str = "", db: Session = Depends(get_db)):
    """Ranked table of units for one metric (highest first)."""
    stmt = select(AdminUnit).where(AdminUnit.level == level)
    if parent_id is not None:
        stmt = stmt.where(AdminUnit.parent_id == parent_id)
    units = list(db.scalars(stmt))
    vals = latest_values(db, [u.id for u in units], parameter, metric, period, dimension)
    rows = [{"id": u.id, "name": u.name, "code": u.code, **vals[u.id]} for u in units if u.id in vals]
    rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


@router.get("/export.csv", tags=["data"])
def export_csv(level: str, parameter: str, metric: str, parent_id: int | None = None, period: str | None = None,
               dimension: str = "", db: Session = Depends(get_db)):
    rows = compare(level, parameter, metric, parent_id, period, dimension, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "unit_id", "code", "name", "parameter", "metric", "dimension", "period", "value",
                "unit", "source", "fetched_at"])
    for r in rows:
        w.writerow([r["rank"], r["id"], r["code"], r["name"], parameter, metric, dimension, r["period"],
                    r["value"], r["unit"], r["source"], r["fetched_at"]])
    fname = f"{parameter}_{metric}_{level}_{date.today().isoformat()}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ------------------------------------------------------------------ live
@router.get("/live/weather/{unit_id}", tags=["live"])
def live_weather(unit_id: int, refresh: bool = False, db: Session = Depends(get_db)):
    """Current weather + 7-day forecast at the unit centroid (Open-Meteo), cached LIVE_CACHE_MINUTES."""
    u = _get_unit(db, unit_id)
    info = live.refresh_weather(db, [u], job="weather_on_demand") if refresh else live.ensure_live_weather(db, [u])
    cur = {o.metric: o for o in db.scalars(select(Observation).where(
        Observation.unit_id == u.id, Observation.parameter == "weather", Observation.period == "current"))}
    today = date.today().isoformat()
    fc_rows = db.scalars(select(Observation).where(Observation.unit_id == u.id, Observation.parameter == "weather",
                                                   Observation.period >= today,
                                                   Observation.metric.like("forecast_%"))).all()
    keymap = {"forecast_tmax_c": "tmax", "forecast_tmin_c": "tmin", "forecast_precip_mm": "precip_mm",
              "forecast_precip_prob": "precip_prob"}
    fc: dict[str, dict] = {}
    for o in fc_rows:
        fc.setdefault(o.period, {"date": o.period})[keymap.get(o.metric, o.metric)] = o.value
    any_cur = next(iter(cur.values()), None)
    return {"unit": unit_dict(u),
            "current": {m: o.value for m, o in cur.items()} | ({"condition": (any_cur.extra or {}).get("condition"),
                                                                "observed_at": (any_cur.extra or {}).get("observed_at"),
                                                                "fetched_at": any_cur.fetched_at.isoformat()}
                                                               if any_cur else {}),
            "forecast": [fc[k] for k in sorted(fc)][:7], "source": "OPEN_METEO", "refresh": info}


@router.get("/live/rainfall/{unit_id}", tags=["live"])
def live_rainfall(unit_id: int, source: str = Query("OPEN_METEO", pattern="^(OPEN_METEO|NASA_POWER)$"),
                  days: int = Query(30, ge=1, le=366), refresh: bool = False, db: Session = Depends(get_db)):
    """Daily rainfall series for the unit; fetched live when missing or `refresh=true`."""
    u = _get_unit(db, unit_id)
    info = None
    have = db.scalar(select(func.count()).where(Observation.unit_id == u.id, Observation.metric == "daily_mm",
                                                Observation.source == source))
    if source == "OPEN_METEO":
        info = (live.refresh_weather(db, [u], job="weather_on_demand") if refresh
                else live.ensure_live_weather(db, [u]) if not have else None)
    elif refresh or not have:
        info = live.refresh_rainfall_nasa(db, [u], days=days)
    series = timeseries(u.id, "rainfall", "daily_mm", "", source, None, None, db)[-days:]
    total = round(sum(r["value"] or 0 for r in series), 1)
    return {"unit": unit_dict(u), "source": source, "days": len(series), "total_mm": total,
            "series": series, "refresh": info}


# ------------------------------------------------------------------ ingest (write, key required)
class UnitIn(BaseModel):
    level: str
    code: str
    name: str
    parent_level: str | None = None
    parent_code: str | None = None
    census_code: str | None = None
    name_local: str | None = None
    geometry: dict | None = None
    lat: float | None = None
    lon: float | None = None


class ObservationIn(BaseModel):
    level: str = Field(description="admin level of the unit")
    code: str = Field(description="LGD (or portal) code of the unit")
    parameter: str
    metric: str
    period: str
    value: float | None
    unit: str | None = None
    dimension: str = ""
    source: str = "PUSH"
    extra: dict | None = None


@router.post("/ingest/units", tags=["ingest"], dependencies=[Depends(require_key)])
def ingest_units(items: list[UnitIn], db: Session = Depends(get_db)):
    done, errors = 0, []
    for it in items:
        parent = None
        if it.parent_level and it.parent_code:
            parent = db.scalar(select(AdminUnit).where(AdminUnit.level == it.parent_level,
                                                       AdminUnit.code == it.parent_code))
            if parent is None:
                errors.append(f"{it.code}: parent {it.parent_level}/{it.parent_code} not found")
                continue
        upsert_unit(db, level=it.level, code=it.code, name=it.name, parent=parent, geometry=it.geometry,
                    source="PUSH", census_code=it.census_code, name_local=it.name_local, lat=it.lat, lon=it.lon)
        done += 1
    db.commit()
    return {"upserted": done, "errors": errors}


@router.post("/ingest/observations", tags=["ingest"], dependencies=[Depends(require_key)])
def ingest_observations(items: list[ObservationIn], db: Session = Depends(get_db)):
    done, errors = 0, []
    cache: dict[tuple, int | None] = {}
    for it in items:
        k = (it.level, it.code)
        if k not in cache:
            cache[k] = db.scalar(select(AdminUnit.id).where(AdminUnit.level == it.level, AdminUnit.code == it.code))
        if cache[k] is None:
            errors.append(f"unit {it.level}/{it.code} not found")
            continue
        if it.parameter not in PARAMETERS:
            errors.append(f"unknown parameter {it.parameter}")
            continue
        upsert_obs(db, unit_id=cache[k], parameter=it.parameter, metric=it.metric, period=it.period,
                   value=it.value, unit=it.unit or metric_meta(it.parameter, it.metric).get("unit"),
                   dimension=it.dimension, source=it.source, extra=it.extra)
        done += 1
    db.commit()
    return {"upserted": done, "errors": errors[:50]}


@router.post("/refresh/{job}", tags=["ingest"], dependencies=[Depends(require_key)])
def refresh(job: str, level: str | None = None, parent_id: int | None = None, db: Session = Depends(get_db)):
    """Run a live-data job now: weather | rainfall | datagov | rollup."""
    if job in ("weather", "rainfall"):
        levels = [level] if level else get_settings().scheduled_level_list
        stmt = select(AdminUnit).where(AdminUnit.level.in_(levels))
        if parent_id is not None:
            stmt = stmt.where(AdminUnit.parent_id == parent_id)
        units = list(db.scalars(stmt))
        return live.refresh_weather(db, units) if job == "weather" else live.refresh_rainfall_nasa(db, units)
    if job == "datagov":
        return live.refresh_datagov(db)
    if job == "rollup":
        return live.rollup(db)
    raise HTTPException(400, "job must be weather | rainfall | datagov | rollup")


@router.get("/ingest/runs", tags=["ingest"])
def ingest_runs(limit: int = 50, db: Session = Depends(get_db)):
    return [{"id": r.id, "job": r.job, "status": r.status, "records": r.records, "message": r.message,
             "started_at": r.started_at.isoformat() if r.started_at else None,
             "finished_at": r.finished_at.isoformat() if r.finished_at else None}
            for r in db.scalars(select(IngestRun).order_by(IngestRun.id.desc()).limit(limit))]
