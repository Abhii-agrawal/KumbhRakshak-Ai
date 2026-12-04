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
from sqlalchemy.types import TypeDecorator

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every backend (SQLite stores them without tzinfo)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(UTC)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), default="operator")  # admin | operator | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Sector(Base):
    """A monitored area of the Mela grounds, with its latest telemetry."""

    __tablename__ = "sectors"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    max_capacity: Mapped[int] = mapped_column(Integer)
    area_m2: Mapped[float | None] = mapped_column(Float, nullable=True)  # surveyed walkable area
    is_hospital: Mapped[bool] = mapped_column(Boolean, default=False)

    current_crowd: Mapped[int] = mapped_column(Integer, default=0)
    fever_cases: Mapped[int] = mapped_column(Integer, default=0)
    dehydration_cases: Mapped[int] = mapped_column(Integer, default=0)
    water_bod_mg_l: Mapped[float] = mapped_column(Float, default=0.0)
    occupancy_pct: Mapped[float] = mapped_column(Float, default=0.0)
    risk_status: Mapped[str] = mapped_column(String(32), default="GREEN_SAFE")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class SectorReading(Base):
    """Time series of sector telemetry, one row per ingested reading."""

    __tablename__ = "sector_readings"
    __table_args__ = (Index("ix_sector_readings_sector_time", "sector_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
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
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


class Alert(Base):
    """A condition raised automatically from telemetry; stays open until the condition clears."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    sector_id: Mapped[str] = mapped_column(ForeignKey("sectors.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # CROWD_CRITICAL | CROWD_EARLY_WARNING | BIO_CLUSTER
    severity: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    acknowledged_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True, index=True)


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
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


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
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
