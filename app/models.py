"""Data model.

AdminUnit   - one row per State / District / Block / Gram Panchayat / Village, keyed by
              LGD code where available, with boundary (GeoJSON) and centroid.
Observation - one value of one parameter/metric for one unit and period, from one source.
              (long/"tidy" format so new parameters need no schema change)
IngestRun   - audit log of every live fetch / import (what, when, how many, errors).
"""
from datetime import datetime, timezone

from sqlalchemy import (JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

LEVELS = ["state", "district", "block", "gp", "village"]
LEVEL_LABELS = {"state": "State", "district": "District", "block": "Block",
                "gp": "Gram Panchayat", "village": "Village"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AdminUnit(Base):
    __tablename__ = "admin_units"
    __table_args__ = (UniqueConstraint("level", "code", name="uq_level_code"),
                      Index("ix_unit_parent", "parent_id"),
                      Index("ix_unit_level_name", "level", "name"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(16), index=True)
    code: Mapped[str] = mapped_column(String(32))            # LGD code (or source code)
    census_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    name_local: Mapped[str | None] = mapped_column(String(200), nullable=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("admin_units.id"), nullable=True)
    state_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    geometry: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # GeoJSON geometry
    centroid_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    centroid_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_sq_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="LGD")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    parent: Mapped["AdminUnit | None"] = relationship(remote_side="AdminUnit.id")


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("unit_id", "parameter", "metric", "dimension", "period", "source", name="uq_obs"),
        Index("ix_obs_lookup", "parameter", "metric", "dimension", "unit_id", "period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("admin_units.id", ondelete="CASCADE"))
    parameter: Mapped[str] = mapped_column(String(32))   # crop | rainfall | weather | population
    metric: Mapped[str] = mapped_column(String(64))      # e.g. production_tonnes, temp_c, total
    # Extra breakdown key, e.g. "Rice|Kharif" for crop; "" when not applicable
    dimension: Mapped[str] = mapped_column(String(100), default="")
    period: Mapped[str] = mapped_column(String(32))      # ISO date, YYYY-MM, YYYY, 2023-24/Kharif, 'current'
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source: Mapped[str] = mapped_column(String(64))
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # crop name, season etc.
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class IngestRun(Base):
    __tablename__ = "ingest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|ok|partial|failed
    records: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
