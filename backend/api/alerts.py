from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Alert, RoadSegment, utcnow
from ..schemas import AlertOut, RoadOut, RoadUpdate
from ..security import CurrentUser, Operator

router = APIRouter(tags=["alerts"])
logger = logging.getLogger("kumbhrakshak.alerts")
DB = Annotated[Session, Depends(get_db)]

_SEVERITY_ORDER = case({"critical": 0, "high": 1, "medium": 2}, value=Alert.severity, else_=3)


@router.get("/api/alerts", response_model=list[AlertOut])
def list_alerts(
    _: CurrentUser,
    db: DB,
    state: Annotated[Literal["open", "all"], Query()] = "open",
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[Alert]:
    stmt = select(Alert)
    if state == "open":
        stmt = stmt.where(Alert.resolved_at.is_(None)).order_by(_SEVERITY_ORDER, Alert.created_at.desc())
    else:
        stmt = stmt.order_by(Alert.created_at.desc())
    return list(db.scalars(stmt.limit(limit)))


@router.post("/api/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(alert_id: int, user: Operator, db: DB) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    if alert.acknowledged_at is None:
        alert.acknowledged_at = utcnow()
        alert.acknowledged_by_id = user.id
        db.commit()
        logger.info("Alert %s (%s %s) acknowledged by %s", alert.id, alert.kind, alert.sector_id, user.username)
    return alert


@router.get("/api/roads", response_model=list[RoadOut])
def list_roads(_: CurrentUser, db: DB) -> list[RoadSegment]:
    return list(db.scalars(select(RoadSegment).order_by(RoadSegment.id)))


@router.patch("/api/roads/{road_id}", response_model=RoadOut)
def update_road(road_id: int, body: RoadUpdate, user: Operator, db: DB) -> RoadSegment:
    """Mark a road or pontoon bridge closed/open; dispatch routing skips closed roads immediately."""
    road = db.get(RoadSegment, road_id)
    if road is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Road not found")
    road.is_open = body.is_open
    db.commit()
    logger.warning(
        "Road %s (%s-%s) %s by %s",
        road.id,
        road.sector_a,
        road.sector_b,
        "opened" if body.is_open else "CLOSED",
        user.username,
    )
    return road
