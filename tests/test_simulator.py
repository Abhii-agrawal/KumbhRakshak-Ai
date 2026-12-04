import random

from backend.db import SessionLocal
from backend.models import Sector, SectorReading
from backend.services import simulator


def test_simulator_stays_near_baseline(client, monkeypatch):
    monkeypatch.setattr(simulator, "SENSOR_PRIORITY_SECONDS", 0)  # earlier tests sent sensor readings
    simulator._baselines.clear()
    with SessionLocal() as db:
        start = {s.id: (s.current_crowd, s.fever_cases) for s in db.query(Sector)}
        readings_before = db.query(SectorReading).count()

    rng = random.Random(42)
    for _ in range(2000):  # ~1.7 hours of 3-second ticks
        simulator.simulate_tick(rng)

    with SessionLocal() as db:
        for s in db.query(Sector):
            crowd0, fever0 = start[s.id]
            assert abs(s.current_crowd - crowd0) < 0.1 * s.max_capacity + 200, s.id
            assert abs(s.fever_cases - fever0) <= 15, s.id
            assert 1.4 <= s.water_bod_mg_l <= 4.8
        assert db.query(SectorReading).count() == readings_before + 2000 * len(start)
        assert db.query(SectorReading).order_by(SectorReading.id.desc()).first().source == "simulator"


def test_simulator_skips_sectors_with_live_sensor_data(client, operator_headers):
    from .conftest import set_sector

    set_sector(client, operator_headers, "SEC_04", crowd=4321)
    simulator.simulate_tick(random.Random(1))
    with SessionLocal() as db:
        assert db.get(Sector, "SEC_04").current_crowd == 4321
