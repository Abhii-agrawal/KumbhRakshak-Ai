from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Dispatch, Incident, RoadSegment, Sector
from ..schemas import AmbulanceRouteResponse, DispatchAmbulanceRequest, DispatchOut
from ..security import CurrentUser, Operator
from ..services.routing import NoRouteError, Road, SectorState, compute_route

router = APIRouter(tags=["dispatch"])
logger = logging.getLogger("kumbhrakshak.dispatch")
DB = Annotated[Session, Depends(get_db)]


@router.post("/api/dispatch-ambulance", response_model=AmbulanceRouteResponse)
def dispatch_ambulance(body: DispatchAmbulanceRequest, user: Operator, db: DB) -> AmbulanceRouteResponse:
    """Compute a green corridor to the nearest hospital hub that avoids red-alert sectors, and log the dispatch."""
    sectors = {s.id: s for s in db.scalars(select(Sector)).all()}
    origin = sectors.get(body.incident_sector_id)
    if origin is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown sector '{body.incident_sector_id}'. Available sectors: {sorted(sectors)}",
        )
    if body.incident_id is not None and db.get(Incident, body.incident_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown incident")

    hospitals = [s.id for s in sectors.values() if s.is_hospital]
    if not hospitals:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="No hospital sector configured")

    states = {sid: SectorState(s.occupancy_pct, s.risk_status) for sid, s in sectors.items()}
    roads = [
        Road(r.sector_a, r.sector_b, r.distance_km, r.base_minutes)
        for r in db.scalars(select(RoadSegment).where(RoadSegment.is_open.is_(True)))
    ]

    best = None
    for hospital in hospitals:
        try:
            route = compute_route(states, roads, origin.id, hospital)
        except NoRouteError:
            continue
        if best is None or route.eta_minutes < best[1].eta_minutes:
            best = (hospital, route)
    if best is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No open road reaches a hospital hub")

    destination_id, route = best
    record = Dispatch(
        incident_id=body.incident_id,
        origin_sector_id=origin.id,
        destination_sector_id=destination_id,
        path=route.path,
        bypassed_red_zones=route.bypassed_red_zones,
        eta_minutes=route.eta_minutes,
        dispatched_by_id=user.id,
    )
    db.add(record)
    db.commit()
    logger.info(
        "Dispatch %s by %s: %s ETA %.1f min", record.id, user.username, " -> ".join(route.path), route.eta_minutes
    )

    def name(sid: str) -> str:
        return sectors[sid].name if sid in sectors else sid

    return AmbulanceRouteResponse(
        dispatch_id=record.id,
        status="DISPATCHED",
        incident_sector=origin.id,
        incident_sector_name=origin.name,
        destination=destination_id,
        destination_name=name(destination_id),
        green_corridor_path=route.path,
        green_corridor_sector_names=[name(s) for s in route.path],
        estimated_eta_minutes=route.eta_minutes,
        route_distance_km=route.distance_km,
        bypassed_red_zones=route.bypassed_red_zones,
        bypassed_red_zone_names=[name(s) for s in route.bypassed_red_zones],
        path_hops=len(route.path) - 1,
        corridor_cleared=True,
        timestamp=record.created_at,
    )


@router.get("/api/dispatches", response_model=list[DispatchOut])
def list_dispatches(_: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=500)] = 50) -> list[Dispatch]:
    return list(db.scalars(select(Dispatch).order_by(Dispatch.created_at.desc()).limit(limit)))
