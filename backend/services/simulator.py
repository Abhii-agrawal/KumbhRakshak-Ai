"""Background telemetry simulator.

Stands in for real field sensors (gate counters, thermal scanners, CPCB water probes).
It writes readings through the same code path as ``POST /api/sector-readings``, so
switching to a real feed means disabling this (``KR_SIMULATION_ENABLED=false``) and
pointing the sensors at that endpoint.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time

from sqlalchemy import select

from ..config import get_settings
from ..db import SessionLocal
from ..models import Sector
from .telemetry import apply_reading, prune_readings

logger = logging.getLogger("kumbhrakshak.simulator")

PRUNE_EVERY_SECONDS = 600


def simulate_tick(rng: random.Random | None = None) -> None:
    rng = rng or random
    with SessionLocal() as db:
        for sector in db.scalars(select(Sector)).all():
            crowd = sector.current_crowd + rng.randint(-25, 38)
            crowd = max(100, min(int(sector.max_capacity * 1.15), crowd))
            apply_reading(
                db,
                sector,
                current_crowd=crowd,
                fever_cases=max(0, sector.fever_cases + rng.choice([-1, 0, 1, 2])),
                dehydration_cases=max(0, sector.dehydration_cases + rng.choice([-2, -1, 0, 1, 3])),
                water_bod_mg_l=max(1.4, min(4.8, sector.water_bod_mg_l + rng.uniform(-0.06, 0.08))),
                source="simulator",
            )
        db.commit()


def prune() -> None:
    with SessionLocal() as db:
        removed = prune_readings(db, get_settings().reading_retention_hours)
        db.commit()
    if removed:
        logger.info("Pruned %d old sector readings", removed)


async def run_simulator(stop: asyncio.Event) -> None:
    interval = get_settings().simulation_interval_seconds
    logger.info("Telemetry simulator started (interval %.1fs)", interval)
    last_prune = 0.0
    while not stop.is_set():
        try:
            await asyncio.to_thread(simulate_tick)
            if time.monotonic() - last_prune > PRUNE_EVERY_SECONDS:
                await asyncio.to_thread(prune)
                last_prune = time.monotonic()
        except Exception:  # keep the loop alive; log and retry next tick
            logger.exception("Simulator tick failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            pass
    logger.info("Telemetry simulator stopped")
