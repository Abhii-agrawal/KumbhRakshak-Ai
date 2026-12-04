"""ORM models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), default="operator")  # admin | operator | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Sector(Base):
    """A monitored area of the Mela grounds, with its latest telemetry."""

    __tablename__ = "sectors"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    max_capacity: Mapped[int] = mapped_column(Integer)
    is_hospital: Mapped[bool] = mapped_column(Boolean, default=False)

    current_crowd: Mapped[int] = mapped_column(Integer, default=0)
    fever_cases: Mapped[int] = mapped_column(Integer, default=0)
    dehydration_cases: Mapped[int] = mapped_column(Integer, default=0)
    water_bod_mg_l: Mapped[float] = mapped_column(Float, default=0.0)
    occupancy_pct: Mapped[float] = mapped_column(Float, default=0.0)
    risk_status: Mapped[str] = mapped_column(String(32), default="GREEN_SAFE")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SectorReading(Base):
    """Time series of sector telemetry, one row per ingested reading."""

    __tablename__ = "sector_readings"
    __table_args__ = (Index("ix_sector_readings_sector_time", "sector_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    source: Mapped[str] = mapped_column(String(32), default="sensor")  # sensor | simulator
    current_crowd: Mapped[int] = mapped_column(Integer)
    fever_cases: Mapped[int] = mapped_column(Integer)
    dehydration_cases: Mapped[int] = mapped_column(Integer)
    water_bod_mg_l: Mapped[float] = mapped_column(Float)
    occupancy_pct: Mapped[float] = mapped_column(Float)
    risk_status: Mapped[str] = mapped_column(String(32))


class RoadSegment(Base):
    """An emergency-vehicle road between two sectors (undirected)."""

    __tablename__ = "road_segments"
    __table_args__ = (UniqueConstraint("sector_a", "sector_b", name="uq_road_pair"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sector_a: Mapped[str] = mapped_column(ForeignKey("sectors.id", ondelete="CASCADE"))
    sector_b: Mapped[str] = mapped_column(ForeignKey("sectors.id", ondelete="CASCADE"))
    distance_km: Mapped[float] = mapped_column(Float)
    base_minutes: Mapped[float] = mapped_column(Float)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id"), index=True)
    type: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    reported_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Dispatch(Base):
    __tablename__ = "dispatches"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    origin_sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id"))
    destination_sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id"))
    path: Mapped[list] = mapped_column(JSON)
    bypassed_red_zones: Mapped[list] = mapped_column(JSON)
    eta_minutes: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), default="dispatched")
    dispatched_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class MissingPerson(Base):
    __tablename__ = "missing_persons"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_city: Mapped[str] = mapped_column(String(128), default="")
    last_seen_sector_id: Mapped[str | None] = mapped_column(ForeignKey("sectors.id"), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="missing", index=True)  # missing|located|reunited
    current_location: Mapped[str] = mapped_column(String(256), default="")
    reported_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
