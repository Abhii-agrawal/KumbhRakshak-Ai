import pytest

from backend.services import risk
from backend.services.routing import NoRouteError, Road, SectorState, compute_route


@pytest.mark.parametrize(
    ("occupancy", "fever", "expected"),
    [
        (90.0, 0, risk.RED_ALERT),
        (90.0, 99, risk.RED_ALERT),  # crowd risk outranks bio risk
        (50.0, 26, risk.PURPLE_BIO_ALERT),
        (70.0, 26, risk.PURPLE_BIO_ALERT),
        (70.0, 25, risk.AMBER_WARNING),
        (85.0, 0, risk.AMBER_WARNING),  # threshold is strictly greater-than
        (65.0, 0, risk.GREEN_SAFE),
    ],
)
def test_classify(occupancy, fever, expected):
    assert risk.classify(occupancy, fever) == expected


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
    return {sid: SectorState(o, risk.classify(o, 0)) for sid, o in occ.items()}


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
