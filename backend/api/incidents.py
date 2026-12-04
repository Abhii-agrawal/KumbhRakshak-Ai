from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Incident, Sector
from ..schemas import IncidentCreate, IncidentOut, IncidentStatus, IncidentUpdate
from ..security import CurrentUser, Operator

router = APIRouter(prefix="/api/incidents", tags=["incidents"])
logger = logging.getLogger("kumbhrakshak.incidents")
DB = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[IncidentOut])
def list_incidents(
    _: CurrentUser,
    db: DB,
    status_filter: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[Incident]:
    stmt = select(Incident).order_by(Incident.created_at.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(Incident.status == status_filter)
    return list(db.scalars(stmt))


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(body: IncidentCreate, user: Operator, db: DB) -> Incident:
    if db.get(Sector, body.sector_id) is None:
        raise HTTPException(status_code=422, detail="Unknown sector")
    incident = Incident(**body.model_dump(), reported_by_id=user.id)
    db.add(incident)
    db.commit()
    logger.info(
        "Incident %s (%s/%s) in %s raised by %s", incident.id, body.type, body.severity, body.sector_id, user.username
    )
    return incident


@router.patch("/{incident_id}", response_model=IncidentOut)
def update_incident(incident_id: int, body: IncidentUpdate, user: Operator, db: DB) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(incident, field, value)
    db.commit()
    logger.info("Incident %s updated by %s: %s", incident.id, user.username, body.model_dump(exclude_none=True))
    return incident
