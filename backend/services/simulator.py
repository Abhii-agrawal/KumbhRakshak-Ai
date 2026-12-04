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


REVERSION = 0.05  # fraction of the gap to baseline closed each tick

# Per-sector values captured on the first tick; the random walk is pulled back toward them
# so long runs keep a realistic mix of safe and congested sectors instead of drifting to the caps.
_baselines: dict[str, tuple[int, int, int, float]] = {}


def _step(rng, current: float, baseline: float, noise: float) -> float:
    return current + REVERSION * (baseline - current) + rng.uniform(-noise, noise)


def simulate_tick(rng: random.Random | None = None) -> None:
    rng = rng or random
    with SessionLocal() as db:
        for sector in db.scalars(select(Sector)).all():
            base = _baselines.setdefault(
                sector.id,
                (sector.current_crowd, sector.fever_cases, sector.dehydration_cases, sector.water_bod_mg_l),
            )
            crowd = round(_step(rng, sector.current_crowd, base[0], 35))
            crowd = max(100, min(int(sector.max_capacity * 1.15), crowd))
            apply_reading(
                db,
                sector,
                current_crowd=crowd,
                fever_cases=max(0, round(_step(rng, sector.fever_cases, base[1], 1.5))),
                dehydration_cases=max(0, round(_step(rng, sector.dehydration_cases, base[2], 2.0))),
                water_bod_mg_l=max(1.4, min(4.8, _step(rng, sector.water_bod_mg_l, base[3], 0.07))),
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
