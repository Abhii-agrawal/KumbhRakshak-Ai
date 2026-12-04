"""Raise, auto-resolve and track alerts from sector telemetry.

Each (sector, kind) has at most one open alert. Clearing thresholds sit below the raising
thresholds (hysteresis) so a sector hovering at a limit does not flood operators.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Alert, Sector, utcnow
from . import risk
from .forecast import EARLY_WARNING_MINUTES, Forecast, sector_forecast

logger = logging.getLogger("kumbhrakshak.alerts")

CROWD_CRITICAL = "CROWD_CRITICAL"
CROWD_EARLY_WARNING = "CROWD_EARLY_WARNING"
BIO_CLUSTER = "BIO_CLUSTER"

CLEAR_FACTOR = 0.9  # crowd alert clears below 90% of its raising threshold
EARLY_WARNING_CLEAR_MINUTES = 25


def _density(s: Sector) -> float | None:
    return risk.density_per_m2(s.current_crowd, s.area_m2)


def _conditions(s: Sector, fc: Forecast) -> dict[str, tuple[bool, bool, str, str]]:
    """kind -> (raise_now, still_active, severity, message)."""
    density = _density(s)
    red = s.risk_status == risk.RED_ALERT
    if density is not None:
        crowd_active = density >= risk.CRITICAL_DENSITY * CLEAR_FACTOR
        crowd_msg = f"{s.name}: {density} persons/m2 (critical is {risk.CRITICAL_DENSITY}). Hold entry, open exits."
    else:
        crowd_active = s.occupancy_pct > risk.RED_OCCUPANCY_PCT * CLEAR_FACTOR
        crowd_msg = f"{s.name}: {s.occupancy_pct}% of capacity. Hold entry, open exits."

    mtc = fc.minutes_to_critical
    early_raise = not red and mtc is not None and mtc <= EARLY_WARNING_MINUTES
    early_active = not red and mtc is not None and mtc <= EARLY_WARNING_CLEAR_MINUTES
    early_msg = (
        f"{s.name}: filling at {fc.inflow_per_min:+.0f} people/min, projected to reach "
        f"{risk.CRITICAL_DENSITY} persons/m2 in ~{mtc:.0f} min. Start diverting inflow now."
        if mtc is not None
        else ""
    )

    rate = risk.fever_rate_per_1000(s.fever_cases, s.current_crowd)
    bio_raise = risk.is_bio_alert(s.fever_cases, s.current_crowd, s.is_hospital)
    bio_active = not s.is_hospital and s.fever_cases >= risk.FEVER_MIN_CASES and rate > risk.FEVER_RATE_PER_1000 * 0.8
    bio_msg = (
        f"{s.name}: {s.fever_cases} fever cases ({rate} per 1,000 present, threshold "
        f"{risk.FEVER_RATE_PER_1000}). Send medical team, check water and sanitation."
    )

    return {
        CROWD_CRITICAL: (red, red or crowd_active, "critical", crowd_msg),
        CROWD_EARLY_WARNING: (early_raise, early_active, "high", early_msg),
        BIO_CLUSTER: (bio_raise, bio_active, "high", bio_msg),
    }


def evaluate_alerts(db: Session) -> int:
    """Open new alerts and resolve cleared ones. Returns number of alerts opened. Caller commits."""
    now = utcnow()
    open_alerts = {(a.sector_id, a.kind): a for a in db.scalars(select(Alert).where(Alert.resolved_at.is_(None)))}
    opened = 0
    for sector in db.scalars(select(Sector)).all():
        fc = sector_forecast(db, sector)
        for kind, (raise_now, still_active, severity, message) in _conditions(sector, fc).items():
            existing = open_alerts.get((sector.id, kind))
            if existing is None and raise_now:
                db.add(Alert(sector_id=sector.id, kind=kind, severity=severity, message=message, created_at=now))
                opened += 1
                logger.warning("ALERT %s %s: %s", kind, sector.id, message)
            elif existing is not None and not still_active:
                existing.resolved_at = now
                logger.info("Alert %s %s resolved", kind, sector.id)
            elif existing is not None and message:
                existing.message = message  # keep the latest figures visible
    # An early warning is superseded once the sector actually goes critical
    for (sid, kind), alert in open_alerts.items():
        if kind == CROWD_EARLY_WARNING and (sid, CROWD_CRITICAL) in open_alerts and alert.resolved_at is None:
            alert.resolved_at = now
    return opened
