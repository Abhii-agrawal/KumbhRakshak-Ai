from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Sector, SectorReading, utcnow
from ..schemas import SectorReadingBatch, SectorReadingOut
from ..security import CurrentUser, Operator
from ..services.alerts import evaluate_alerts
from ..services.telemetry import apply_reading, as_utc, build_snapshot

router = APIRouter(tags=["telemetry"])
DB = Annotated[Session, Depends(get_db)]


@router.get("/api/kumbh-live-telemetry")
def live_telemetry(_: CurrentUser, db: DB) -> dict:
    """Latest state of every sector plus venue-wide aggregates. Reading does not change data."""
    return build_snapshot(db)


@router.get("/api/sectors/{sector_id}/readings", response_model=list[SectorReadingOut])
def sector_history(
    sector_id: str,
    _: CurrentUser,
    db: DB,
    minutes: Annotated[int, Query(ge=1, le=24 * 60)] = 60,
    limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> list[SectorReading]:
    if db.get(Sector, sector_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown sector")
    since = utcnow() - timedelta(minutes=minutes)
    stmt = (
        select(SectorReading)
        .where(SectorReading.sector_id == sector_id, SectorReading.recorded_at >= since)
        .order_by(SectorReading.recorded_at.desc())
        .limit(limit)
    )
    return list(reversed(db.scalars(stmt).all()))


@router.post("/api/sector-readings", status_code=status.HTTP_202_ACCEPTED)
def ingest_readings(body: SectorReadingBatch, _: Operator, db: DB) -> dict:
    """Ingest readings from field sensors. Each reading becomes the sector's current state."""
    sectors = {s.id: s for s in db.scalars(select(Sector)).all()}
    unknown = sorted({r.sector_id for r in body.readings} - sectors.keys())
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown sectors: {unknown}")
    for r in sorted(body.readings, key=lambda r: as_utc(r.recorded_at) or utcnow()):
        apply_reading(
            db,
            sectors[r.sector_id],
            current_crowd=r.current_crowd,
            fever_cases=r.fever_cases,
            dehydration_cases=r.dehydration_cases,
            water_bod_mg_l=r.water_bod_mg_l,
            source="sensor",
            recorded_at=r.recorded_at,
        )
    db.flush()
    evaluate_alerts(db)
    db.commit()
    return {"accepted": len(body.readings)}
