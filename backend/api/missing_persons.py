from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MissingPerson, Sector
from ..schemas import MissingPersonCreate, MissingPersonOut, MissingPersonUpdate, MissingStatus
from ..security import CurrentUser, Operator

router = APIRouter(prefix="/api/missing-persons", tags=["missing persons"])
logger = logging.getLogger("kumbhrakshak.missing")
DB = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[MissingPersonOut])
def search_missing_persons(
    user: CurrentUser,
    db: DB,
    q: Annotated[str | None, Query(max_length=128)] = None,
    status_filter: Annotated[MissingStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[MissingPerson]:
    stmt = select(MissingPerson).order_by(MissingPerson.updated_at.desc()).limit(limit)
    if q:
        term = f"%{q.strip()}%"
        conditions = [MissingPerson.name.ilike(term), MissingPerson.home_city.ilike(term)]
        if q.strip().isdigit():
            conditions.append(MissingPerson.id == int(q.strip()))
        stmt = stmt.where(or_(*conditions))
    if status_filter:
        stmt = stmt.where(MissingPerson.status == status_filter)
    people = list(db.scalars(stmt))
    if user.role == "viewer":  # family contact numbers are visible only to staff who act on them
        return [
            MissingPersonOut.model_validate(p).model_copy(update={"contact_phone": _mask(p.contact_phone)})
            for p in people
        ]
    return people


def _mask(phone: str) -> str:
    digits = [c for c in phone if c.isdigit()]
    return "•••••" + "".join(digits[-3:]) if len(digits) > 3 else "•••"


@router.post("", response_model=MissingPersonOut, status_code=status.HTTP_201_CREATED)
def report_missing_person(body: MissingPersonCreate, user: Operator, db: DB) -> MissingPerson:
    if body.last_seen_sector_id and db.get(Sector, body.last_seen_sector_id) is None:
        raise HTTPException(status_code=422, detail="Unknown sector")
    person = MissingPerson(**body.model_dump(), reported_by_id=user.id)
    db.add(person)
    db.commit()
    logger.info("Missing-person report %s filed by %s", person.id, user.username)
    return person


@router.patch("/{person_id}", response_model=MissingPersonOut)
def update_missing_person(person_id: int, body: MissingPersonUpdate, user: Operator, db: DB) -> MissingPerson:
    person = db.get(MissingPerson, person_id)
    if person is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(person, field, value)
    db.commit()
    logger.info("Missing-person report %s updated by %s", person.id, user.username)
    return person
