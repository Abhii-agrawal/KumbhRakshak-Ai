"""Short-horizon crowd forecast from recent readings (least-squares linear trend).

Gives control rooms lead time: a sector filling at a steady rate is flagged before it
reaches crush-risk density, not after.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Sector, SectorReading, utcnow
from . import risk
from .telemetry import as_utc

TREND_WINDOW_MINUTES = 3
MIN_POINTS = 3
HORIZON_MINUTES = 15
EARLY_WARNING_MINUTES = 15
MAX_LOOKAHEAD_MINUTES = 120


@dataclass(frozen=True)
class Forecast:
    inflow_per_min: float | None  # net people per minute (negative = emptying)
    predicted_density_per_m2: float | None  # at HORIZON_MINUTES
    minutes_to_critical: float | None  # None if not rising towards critical or already there


def linear_slope(points: list[tuple[float, float]]) -> float | None:
    """Slope of y over x by least squares; None if not enough spread in x."""
    n = len(points)
    if n < MIN_POINTS:
        return None
    mean_x = sum(x for x, _ in points) / n
    mean_y = sum(y for _, y in points) / n
    var_x = sum((x - mean_x) ** 2 for x, _ in points)
    if var_x < 1e-9:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in points) / var_x


def forecast_from_points(points: list[tuple[float, float]], current_crowd: int, area_m2: float | None) -> Forecast:
    slope = linear_slope(points)
    if slope is None:
        return Forecast(None, None, None)
    inflow = round(slope, 1)
    if not area_m2:
        return Forecast(inflow, None, None)

    predicted = max(0.0, current_crowd + slope * HORIZON_MINUTES) / area_m2
    critical_people = risk.CRITICAL_DENSITY * area_m2
    minutes = None
    if slope > 0 and current_crowd < critical_people:
        minutes = (critical_people - current_crowd) / slope
        minutes = round(minutes, 1) if minutes <= MAX_LOOKAHEAD_MINUTES else None
    return Forecast(inflow, round(predicted, 2), minutes)


def sector_forecast(db: Session, sector: Sector) -> Forecast:
    since = utcnow() - timedelta(minutes=TREND_WINDOW_MINUTES)
    rows = db.execute(
        select(SectorReading.recorded_at, SectorReading.current_crowd)
        .where(SectorReading.sector_id == sector.id, SectorReading.recorded_at >= since)
        .order_by(SectorReading.recorded_at)
    ).all()
    if not rows:
        return Forecast(None, None, None)
    t0 = as_utc(rows[0][0])
    points = [((as_utc(t) - t0).total_seconds() / 60.0, float(c)) for t, c in rows]
    return forecast_from_points(points, sector.current_crowd, sector.area_m2)
