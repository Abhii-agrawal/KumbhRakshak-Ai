import pytest

from backend.services import risk
from backend.services.routing import NoRouteError, Road, SectorState, compute_route


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"density": 4.0}, risk.RED_ALERT),  # crush-risk density
        ({"density": 4.5, "fever_cases": 99, "current_crowd": 1000}, risk.RED_ALERT),  # crowd outranks bio
        ({"density": 2.5}, risk.AMBER_WARNING),
        ({"density": 1.0}, risk.GREEN_SAFE),
        ({"occupancy": 90.0}, risk.RED_ALERT),  # no surveyed area: fall back to capacity
        ({"occupancy": 70.0}, risk.AMBER_WARNING),
        ({"density": 1.0, "fever_cases": 30, "current_crowd": 3000}, risk.PURPLE_BIO_ALERT),  # 10 per 1,000
        ({"density": 1.0, "fever_cases": 30, "current_crowd": 8000}, risk.GREEN_SAFE),  # 3.75 per 1,000
        ({"density": 1.0, "fever_cases": 8, "current_crowd": 400}, risk.GREEN_SAFE),  # below minimum count
        ({"density": 1.0, "fever_cases": 40, "current_crowd": 500, "is_hospital": True}, risk.GREEN_SAFE),
    ],
)
def test_classify(kwargs, expected):
    occupancy = kwargs.pop("occupancy", 50.0)
    fever = kwargs.pop("fever_cases", 0)
    assert risk.classify(occupancy, fever, **kwargs) == expected


def test_forecast_rising_crowd():
    from backend.services.forecast import forecast_from_points

    # 100 m2 area, +20 people/min, 200 people now -> critical (400) in 10 minutes
    points = [(0, 120.0), (1, 140.0), (2, 160.0), (3, 180.0), (4, 200.0)]
    fc = forecast_from_points(points, 200, 100.0)
    assert fc.inflow_per_min == 20.0
    assert fc.minutes_to_critical == 10.0
    assert fc.predicted_density_per_m2 == 5.0


def test_forecast_flat_or_falling_has_no_eta():
    from backend.services.forecast import forecast_from_points

    assert forecast_from_points([(0, 200.0), (1, 190.0), (2, 180.0)], 180, 100.0).minutes_to_critical is None
    assert forecast_from_points([(0, 200.0), (1, 201.0)], 201, 100.0).inflow_per_min is None  # too few points


def test_occupancy_handles_zero_capacity():
    assert risk.occupancy_pct(10, 0) == 0.0
    assert risk.occupancy_pct(425, 500) == 85.0


ROADS = [
    Road("A", "H", 1.0, 3.0),  # direct, short
    Road("A", "B", 1.0, 3.0),
    Road("B", "H", 1.0, 3.0),
    Road("A", "C", 2.0, 4.0),
    Road("C", "H", 2.0, 4.0),
]


def _states(**occ):
    return {sid: SectorState(o, risk.classify(o, 0)) for sid, o in occ.items()}  # capacity-based fallback


def test_route_takes_direct_road_when_clear():
    route = compute_route(_states(A=20, B=20, C=20, H=20), ROADS, "A", "H")
    assert route.path == ["A", "H"]
    assert route.eta_minutes == 3.5  # 3.0 * 0.95 clamped to the minimum
    assert route.bypassed_red_zones == []


def test_route_avoids_red_zone_and_reports_bypass():
    roads = [r for r in ROADS if (r.a, r.b) != ("A", "H")]
    route = compute_route(_states(A=20, B=95, C=20, H=20), roads, "A", "H")
    assert route.path == ["A", "C", "H"]
    assert route.bypassed_red_zones == ["B"]
    assert route.distance_km == 4.0
    assert route.eta_minutes == pytest.approx(7.6)


def test_route_prefers_amber_over_red():
    roads = [r for r in ROADS if (r.a, r.b) != ("A", "H")]
    route = compute_route(_states(A=20, B=95, C=70, H=20), roads, "A", "H")
    assert route.path == ["A", "C", "H"]


def test_route_to_self():
    route = compute_route(_states(H=20), ROADS, "H", "H")
    assert route.path == ["H"]


def test_no_route_raises():
    with pytest.raises(NoRouteError):
        compute_route(_states(A=20, Z=20), [Road("A", "B", 1, 1)], "A", "Z")


def test_production_requires_strong_secret():
    from pydantic import ValidationError

    from backend.config import Settings

    with pytest.raises(ValidationError, match="KR_JWT_SECRET"):
        Settings(environment="production")
    with pytest.raises(ValidationError, match="KR_JWT_SECRET"):
        Settings(environment="production", jwt_secret="too-short")
    with pytest.raises(ValidationError, match="CORS"):
        Settings(environment="production", jwt_secret="x" * 40, cors_origins="*")
    assert Settings(environment="production", jwt_secret="x" * 40).is_production
