"""Sector alert-level rules."""

from __future__ import annotations

RED_OCCUPANCY_PCT = 85.0
AMBER_OCCUPANCY_PCT = 65.0
BIO_ALERT_FEVER_CASES = 25
SAFE_BOD_MG_L = 3.0  # CPCB bathing-water criterion

RED_ALERT = "RED_ALERT"
PURPLE_BIO_ALERT = "PURPLE_BIO_ALERT"
AMBER_WARNING = "AMBER_WARNING"
GREEN_SAFE = "GREEN_SAFE"


def occupancy_pct(current_crowd: int, max_capacity: int) -> float:
    if max_capacity <= 0:
        return 0.0
    return round(current_crowd / max_capacity * 100.0, 2)


def classify(occupancy: float, fever_cases: int) -> str:
    """Crowd-crush risk outranks bio risk, which outranks moderate crowding."""
    if occupancy > RED_OCCUPANCY_PCT:
        return RED_ALERT
    if fever_cases > BIO_ALERT_FEVER_CASES:
        return PURPLE_BIO_ALERT
    if occupancy > AMBER_OCCUPANCY_PCT:
        return AMBER_WARNING
    return GREEN_SAFE


def is_red(occupancy: float, risk_status: str) -> bool:
    return risk_status == RED_ALERT or occupancy > RED_OCCUPANCY_PCT
