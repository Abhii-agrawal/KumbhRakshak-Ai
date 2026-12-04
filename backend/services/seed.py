"""Idempotent reference-data seeding: sectors, road network and the first admin user."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import RoadSegment, Sector, User
from ..security import hash_password
from .telemetry import apply_reading

logger = logging.getLogger("kumbhrakshak.seed")

HOSPITAL_SECTOR_ID = "SEC_05"

# (sector A, sector B, distance km, base travel minutes)
DEFAULT_ROADS = [
    ("SEC_01", "SEC_02", 1.2, 3.0),  # Sangam Nose - Pontoon Bridge 3
    ("SEC_01", "SEC_03", 1.8, 4.0),  # Sangam Nose - Akhara Sector 4
    ("SEC_01", "SEC_05", 2.2, 5.2),  # Sangam Nose - Hospital Hub (VIP arterial)
    ("SEC_02", "SEC_04", 2.6, 5.5),  # Pontoon Bridge 3 - Subedarganj Holding
    ("SEC_02", "SEC_05", 1.6, 3.8),  # Pontoon Bridge 3 - Hospital Hub
    ("SEC_03", "SEC_05", 1.4, 3.2),  # Akhara Tent City - Hospital Hub
    ("SEC_03", "SEC_06", 2.5, 5.0),  # Akhara Tent City - Arail Ghat
    ("SEC_04", "SEC_05", 2.4, 4.8),  # Subedarganj - Hospital Hub
    ("SEC_06", "SEC_01", 2.0, 4.5),  # Arail Ghat - Sangam Nose via Pontoon Road
    ("SEC_06", "SEC_05", 3.2, 6.2),  # Arail Ghat - Hospital Hub via New Yamuna Bypass
]

DEV_ADMIN_PASSWORD = "kumbh-dev-admin"  # noqa: S105 - development only; production requires KR_ADMIN_PASSWORD


def _backfill_areas(db: Session, csv_path: Path) -> None:
    """Fill in surveyed areas for sectors created before area was tracked."""
    with csv_path.open(encoding="utf-8", newline="") as f:
        areas = {r["sector_id"].strip(): r.get("area_m2") for r in csv.DictReader(f)}
    for sector in db.scalars(select(Sector).where(Sector.area_m2.is_(None))):
        if areas.get(sector.id):
            sector.area_m2 = float(areas[sector.id])


def seed_sectors(db: Session, csv_path: Path) -> int:
    if db.scalar(select(func.count()).select_from(Sector)):
        _backfill_areas(db, csv_path)
        return 0
    added = 0
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            sector = Sector(
                id=row["sector_id"].strip(),
                name=row["sector_name"].strip(),
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
                max_capacity=int(row["max_capacity"]),
                area_m2=float(row["area_m2"]) if row.get("area_m2") else None,
                is_hospital=row["sector_id"].strip() == HOSPITAL_SECTOR_ID,
            )
            db.add(sector)
            apply_reading(
                db,
                sector,
                current_crowd=int(row["current_crowd"]),
                fever_cases=int(row["fever_cases"]),
                dehydration_cases=int(row["dehydration_cases"]),
                water_bod_mg_l=float(row["water_bod_mg_l"]),
                source="seed",
            )
            added += 1
    return added


def seed_roads(db: Session) -> int:
    if db.scalar(select(func.count()).select_from(RoadSegment)):
        return 0
    for a, b, km, minutes in DEFAULT_ROADS:
        db.add(RoadSegment(sector_a=a, sector_b=b, distance_km=km, base_minutes=minutes))
    return len(DEFAULT_ROADS)


def seed_admin(db: Session, settings: Settings) -> bool:
    if db.scalar(select(func.count()).select_from(User)):
        return False
    if settings.admin_password is not None:
        password = settings.admin_password.get_secret_value()
    elif not settings.is_production:
        password = DEV_ADMIN_PASSWORD
        logger.warning(
            "No KR_ADMIN_PASSWORD set; created development admin '%s' with the default password. "
            "Never use this in production.",
            settings.admin_username,
        )
    else:
        logger.error("No users exist and KR_ADMIN_PASSWORD is not set; nobody can log in.")
        return False
    db.add(
        User(
            username=settings.admin_username,
            full_name="Incident Commander",
            password_hash=hash_password(password),
            role="admin",
        )
    )
    return True


def seed_all(db: Session, settings: Settings) -> None:
    sectors = seed_sectors(db, settings.seed_csv)
    db.flush()
    roads = seed_roads(db)
    admin = seed_admin(db, settings)
    db.commit()
    if sectors or roads or admin:
        logger.info("Seeded %d sectors, %d roads, admin user: %s", sectors, roads, admin)
