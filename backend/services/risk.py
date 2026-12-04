"""Sector alert-level rules.

Crowd risk is judged on density (persons per square metre), the measure crowd-safety
practice uses for crush risk, when a sector's area is known. Occupancy of a nominal
capacity is the fallback for sectors whose area has not been surveyed.
"""

from __future__ import annotations

# Crowd density thresholds, persons/m^2. Around 4-5/m^2 a moving crowd loses individual
# control and crush risk rises sharply; below 2/m^2 people can still move freely.
CRITICAL_DENSITY = 4.0
DENSE_DENSITY = 2.0

# Fallback thresholds when area is unknown (percent of nominal capacity)
RED_OCCUPANCY_PCT = 85.0
AMBER_OCCUPANCY_PCT = 65.0

# Fever surveillance: rate per 1,000 people present, with a minimum count so that
# a handful of cases in a small crowd does not trigger an alert.
FEVER_RATE_PER_1000 = 5.0
FEVER_MIN_CASES = 10

SAFE_BOD_MG_L = 3.0  # CPCB bathing-water criterion

RED_ALERT = "RED_ALERT"
PURPLE_BIO_ALERT = "PURPLE_BIO_ALERT"
AMBER_WARNING = "AMBER_WARNING"
GREEN_SAFE = "GREEN_SAFE"


def occupancy_pct(current_crowd: int, max_capacity: int) -> float:
    if max_capacity <= 0:
        return 0.0
    return round(current_crowd / max_capacity * 100.0, 2)


def density_per_m2(current_crowd: int, area_m2: float | None) -> float | None:
    if not area_m2 or area_m2 <= 0:
        return None
    return round(current_crowd / area_m2, 2)


def fever_rate_per_1000(fever_cases: int, current_crowd: int) -> float:
    if current_crowd <= 0:
        return 0.0
    return round(fever_cases / current_crowd * 1000.0, 2)


def crowd_level(occupancy: float, density: float | None) -> str:
    if density is not None:
        if density >= CRITICAL_DENSITY:
            return RED_ALERT
        if density >= DENSE_DENSITY:
            return AMBER_WARNING
        return GREEN_SAFE
    if occupancy > RED_OCCUPANCY_PCT:
        return RED_ALERT
    if occupancy > AMBER_OCCUPANCY_PCT:
        return AMBER_WARNING
    return GREEN_SAFE


def is_bio_alert(fever_cases: int, current_crowd: int, is_hospital: bool = False) -> bool:
    """Hospitals are excluded: fever patients there are expected, not an outbreak signal."""
    if is_hospital or fever_cases < FEVER_MIN_CASES:
        return False
    return fever_rate_per_1000(fever_cases, current_crowd) > FEVER_RATE_PER_1000


def classify(
    occupancy: float,
    fever_cases: int,
    *,
    current_crowd: int = 0,
    density: float | None = None,
    is_hospital: bool = False,
) -> str:
    """Crowd-crush risk outranks bio risk, which outranks dense crowding."""
    level = crowd_level(occupancy, density)
    if level == RED_ALERT:
        return RED_ALERT
    if is_bio_alert(fever_cases, current_crowd, is_hospital):
        return PURPLE_BIO_ALERT
    return level


def is_red(occupancy: float, risk_status: str) -> bool:
    return risk_status == RED_ALERT
