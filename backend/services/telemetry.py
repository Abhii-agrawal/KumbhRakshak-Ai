"""Ingesting sector readings and building the live telemetry snapshot."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Sector, SectorReading, utcnow
from . import risk


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite drops tzinfo; treat naive datetimes as UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def apply_reading(
    db: Session,
    sector: Sector,
    *,
    current_crowd: int,
    fever_cases: int,
    dehydration_cases: int,
    water_bod_mg_l: float,
    source: str,
    recorded_at: datetime | None = None,
) -> SectorReading:
    """Record a reading; it becomes the sector's current state unless a newer one exists.

    Caller commits.
    """
    recorded_at = as_utc(recorded_at) or utcnow()
    occ = risk.occupancy_pct(current_crowd, sector.max_capacity)
    status = risk.classify(
        occ,
        fever_cases,
        current_crowd=current_crowd,
        density=risk.density_per_m2(current_crowd, sector.area_m2),
        is_hospital=bool(sector.is_hospital),
    )

    reading = SectorReading(
        sector_id=sector.id,
        recorded_at=recorded_at,
        source=source,
        current_crowd=current_crowd,
        fever_cases=fever_cases,
        dehydration_cases=dehydration_cases,
        water_bod_mg_l=round(water_bod_mg_l, 2),
        occupancy_pct=occ,
        risk_status=status,
    )
    db.add(reading)

    last = as_utc(sector.updated_at)
    if last is not None and sector.risk_status and recorded_at < last:
        return reading  # late-arriving reading: keep in history only

    sector.current_crowd = current_crowd
    sector.fever_cases = fever_cases
    sector.dehydration_cases = dehydration_cases
    sector.water_bod_mg_l = round(water_bod_mg_l, 2)
    sector.occupancy_pct = occ
    sector.risk_status = status
    sector.updated_at = recorded_at
    return reading


def sector_to_dict(s: Sector) -> dict:
    updated = as_utc(s.updated_at)
    return {
        "sector_id": s.id,
        "sector_name": s.name,
        "latitude": s.latitude,
        "longitude": s.longitude,
        "max_capacity": s.max_capacity,
        "area_m2": s.area_m2,
        "density_per_m2": risk.density_per_m2(s.current_crowd, s.area_m2),
        "fever_rate_per_1000": risk.fever_rate_per_1000(s.fever_cases, s.current_crowd),
        "is_hospital": s.is_hospital,
        "current_crowd": s.current_crowd,
        "fever_cases": s.fever_cases,
        "dehydration_cases": s.dehydration_cases,
        "water_bod_mg_l": s.water_bod_mg_l,
        "occupancy_pct": s.occupancy_pct,
        "risk_status": s.risk_status,
        "updated_at": updated.isoformat() if updated else None,
    }


def build_snapshot(db: Session) -> dict:
    from .forecast import HORIZON_MINUTES, sector_forecast  # local import: forecast imports this module

    sectors = db.scalars(select(Sector).order_by(Sector.id)).all()
    records = []
    for s in sectors:
        record = sector_to_dict(s)
        fc = sector_forecast(db, s)
        record["inflow_per_min"] = fc.inflow_per_min
        record["predicted_density_per_m2"] = fc.predicted_density_per_m2
        record["minutes_to_critical"] = fc.minutes_to_critical
        records.append(record)

    total_crowd = sum(r["current_crowd"] for r in records)
    total_capacity = sum(r["max_capacity"] for r in records)
    avg_bod = round(sum(r["water_bod_mg_l"] for r in records) / len(records), 2) if records else 0.0
    last_update = max((as_utc(s.updated_at) for s in sectors if s.updated_at), default=None)

    return {
        "event_context": "Prayagraj Kumbh Mela (Triveni Sangam)",
        "timestamp": utcnow().isoformat(),
        "data_as_of": last_update.isoformat() if last_update else None,
        "forecast_horizon_minutes": HORIZON_MINUTES,
        "thresholds": {
            "critical_density_per_m2": risk.CRITICAL_DENSITY,
            "dense_density_per_m2": risk.DENSE_DENSITY,
            "fever_rate_per_1000": risk.FEVER_RATE_PER_1000,
            "fever_min_cases": risk.FEVER_MIN_CASES,
        },
        "summary": {
            "total_crowd": total_crowd,
            "total_capacity": total_capacity,
            "overall_occupancy_pct": risk.occupancy_pct(total_crowd, total_capacity),
            "active_red_alerts": sum(1 for r in records if r["risk_status"] == risk.RED_ALERT),
            "early_warnings": sum(
                1 for r in records if r["risk_status"] != risk.RED_ALERT and (r["minutes_to_critical"] or 999) <= 15
            ),
            "total_fever_flags": sum(r["fever_cases"] for r in records),
            "total_dehydration_cases": sum(r["dehydration_cases"] for r in records),
            "avg_water_bod_mg_l": avg_bod,
            "water_safety_index": "SAFE" if avg_bod < risk.SAFE_BOD_MG_L else "POLLUTED_MONITOR",
        },
        "sectors": records,
    }


def prune_readings(db: Session, retention_hours: int) -> int:
    cutoff = utcnow() - timedelta(hours=retention_hours)
    result = db.execute(delete(SectorReading).where(SectorReading.recorded_at < cutoff))
    return result.rowcount or 0


def prune_closed_cases(db: Session, retention_days: int) -> int:
    """Delete personal data of reunited missing-person cases after the retention period."""
    from ..models import MissingPerson

    cutoff = utcnow() - timedelta(days=retention_days)
    result = db.execute(
        delete(MissingPerson).where(MissingPerson.status == "reunited", MissingPerson.updated_at < cutoff)
    )
    return result.rowcount or 0
