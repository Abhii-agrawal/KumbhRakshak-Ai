from datetime import UTC, datetime, timedelta

import pytest

from backend.config import get_settings
from backend.security import login_rate_limiter

from .conftest import set_sector


# ----------------------------------------------------------------- ops
def test_health_and_ready(client):
    assert client.get("/health").json()["status"] == "HEALTHY"
    assert client.get("/ready").json()["status"] == "READY"


def test_security_headers(client):
    res = client.get("/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in res.headers["Content-Security-Policy"]
    assert res.headers["X-Request-ID"]


def test_request_id_is_sanitised(client):
    res = client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert "\n" not in res.headers["X-Request-ID"]
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"


def test_unknown_api_route_is_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.json()["detail"] == "Not found"


# ----------------------------------------------------------------- auth
def test_login_rejects_bad_password(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert res.status_code == 401
    res = client.post("/api/auth/login", json={"username": "nobody", "password": "wrong"})
    assert res.status_code == 401


def test_protected_routes_need_token(client):
    for method, path in [
        ("get", "/api/kumbh-live-telemetry"),
        ("post", "/api/dispatch-ambulance"),
        ("get", "/api/incidents"),
        ("get", "/api/missing-persons"),
        ("get", "/api/auth/me"),
    ]:
        assert getattr(client, method)(path).status_code == 401, path


def test_invalid_token_rejected(client):
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401


def test_me(client, admin_headers):
    res = client.get("/api/auth/me", headers=admin_headers)
    assert res.json()["username"] == "admin"
    assert res.json()["role"] == "admin"
    assert "password_hash" not in res.json()


def test_roles_enforced(client, viewer_headers, operator_headers):
    # viewers can read but not act
    assert client.get("/api/kumbh-live-telemetry", headers=viewer_headers).status_code == 200
    res = client.post("/api/dispatch-ambulance", json={"incident_sector_id": "SEC_01"}, headers=viewer_headers)
    assert res.status_code == 403
    # operators cannot manage users
    res = client.post(
        "/api/users",
        json={"username": "x-user", "password": "long-enough-pass", "role": "admin"},
        headers=operator_headers,
    )
    assert res.status_code == 403


def test_create_user_validation(client, admin_headers):
    res = client.post("/api/users", json={"username": "shorty", "password": "short"}, headers=admin_headers)
    assert res.status_code == 422


def test_login_rate_limit(client, monkeypatch):
    login_rate_limiter.reset()
    monkeypatch.setattr(get_settings(), "login_rate_limit_per_minute", 3)
    codes = [
        client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code for _ in range(4)
    ]
    assert codes == [401, 401, 401, 429]
    login_rate_limiter.reset()


# ----------------------------------------------------------------- telemetry
def test_telemetry_shape_and_rules(client, viewer_headers):
    data = client.get("/api/kumbh-live-telemetry", headers=viewer_headers).json()
    assert len(data["sectors"]) == 6
    summary = data["summary"]
    assert summary["total_crowd"] == sum(s["current_crowd"] for s in data["sectors"])
    for s in data["sectors"]:
        assert s["density_per_m2"] == round(s["current_crowd"] / s["area_m2"], 2)
        dens = s["density_per_m2"]
        bio = not s["is_hospital"] and s["fever_cases"] >= 10 and s["fever_rate_per_1000"] > 5
        expected = (
            "RED_ALERT" if dens >= 4 else "PURPLE_BIO_ALERT" if bio else "AMBER_WARNING" if dens >= 2 else "GREEN_SAFE"
        )
        assert s["risk_status"] == expected, s
        assert "minutes_to_critical" in s and "inflow_per_min" in s


def test_telemetry_read_is_stable(client, viewer_headers):
    a = client.get("/api/kumbh-live-telemetry", headers=viewer_headers).json()["summary"]
    b = client.get("/api/kumbh-live-telemetry", headers=viewer_headers).json()["summary"]
    assert a == b  # reading must not mutate data (simulator is off in tests)


def test_ingest_updates_state_and_history(client, operator_headers):
    set_sector(client, operator_headers, "SEC_06", crowd=4100)  # 1,000 m2 -> 4.1 persons/m2
    sectors = {
        s["sector_id"]: s for s in client.get("/api/kumbh-live-telemetry", headers=operator_headers).json()["sectors"]
    }
    assert sectors["SEC_06"]["density_per_m2"] == 4.1
    assert sectors["SEC_06"]["risk_status"] == "RED_ALERT"

    history = client.get("/api/sectors/SEC_06/readings?minutes=5", headers=operator_headers).json()
    assert history[-1]["current_crowd"] == 4100
    assert history[-1]["source"] == "sensor"


def test_late_reading_does_not_overwrite_current_state(client, operator_headers):
    set_sector(client, operator_headers, "SEC_03", crowd=1000)
    old = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    res = client.post(
        "/api/sector-readings",
        json={
            "readings": [
                {
                    "sector_id": "SEC_03",
                    "current_crowd": 7999,
                    "fever_cases": 0,
                    "dehydration_cases": 0,
                    "water_bod_mg_l": 2.0,
                    "recorded_at": old,
                }
            ]
        },
        headers=operator_headers,
    )
    assert res.status_code == 202
    sectors = {
        s["sector_id"]: s for s in client.get("/api/kumbh-live-telemetry", headers=operator_headers).json()["sectors"]
    }
    assert sectors["SEC_03"]["current_crowd"] == 1000


@pytest.mark.parametrize(
    "reading",
    [
        {"sector_id": "SEC_99", "current_crowd": 1, "fever_cases": 0, "dehydration_cases": 0, "water_bod_mg_l": 1},
        {"sector_id": "SEC_01", "current_crowd": -1, "fever_cases": 0, "dehydration_cases": 0, "water_bod_mg_l": 1},
        {
            "sector_id": "SEC_01",
            "current_crowd": 1,
            "fever_cases": 0,
            "dehydration_cases": 0,
            "water_bod_mg_l": 1,
            "recorded_at": "2999-01-01T00:00:00Z",
        },
    ],
)
def test_ingest_validation(client, operator_headers, reading):
    res = client.post("/api/sector-readings", json={"readings": [reading]}, headers=operator_headers)
    assert res.status_code == 422


def test_unknown_sector_history_404(client, viewer_headers):
    assert client.get("/api/sectors/NOPE/readings", headers=viewer_headers).status_code == 404


# ----------------------------------------------------------------- dispatch
def test_dispatch_avoids_red_zone(client, operator_headers):
    # SEC_02 red; SEC_01's direct arterial to the hospital touches red SEC_01 itself, as do all its roads,
    # so the choice is decided by the other end of each road.
    set_sector(client, operator_headers, "SEC_01", crowd=1000)
    set_sector(client, operator_headers, "SEC_02", crowd=1150)  # 95.8% -> red
    set_sector(client, operator_headers, "SEC_03", crowd=1000)
    set_sector(client, operator_headers, "SEC_05", crowd=100)
    res = client.post("/api/dispatch-ambulance", json={"incident_sector_id": "sec_01"}, headers=operator_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["incident_sector"] == "SEC_01"
    assert body["destination"] == "SEC_05"
    assert body["green_corridor_path"][0] == "SEC_01"
    assert body["green_corridor_path"][-1] == "SEC_05"
    assert "SEC_02" not in body["green_corridor_path"]
    assert "SEC_02" in body["bypassed_red_zones"]
    assert body["estimated_eta_minutes"] > 0

    log = client.get("/api/dispatches", headers=operator_headers).json()
    assert log[0]["id"] == body["dispatch_id"]


@pytest.mark.parametrize("origin", ["SEC_01", "SEC_02", "SEC_03", "SEC_04", "SEC_06"])
def test_dispatch_from_every_sector(client, operator_headers, origin):
    res = client.post("/api/dispatch-ambulance", json={"incident_sector_id": origin}, headers=operator_headers)
    assert res.status_code == 200
    path = res.json()["green_corridor_path"]
    assert path[0] == origin and path[-1] == "SEC_05"


def test_dispatch_unknown_sector(client, operator_headers):
    res = client.post("/api/dispatch-ambulance", json={"incident_sector_id": "SEC_UNKNOWN"}, headers=operator_headers)
    assert res.status_code == 400


# ----------------------------------------------------------------- incidents
def test_incident_lifecycle(client, operator_headers, viewer_headers):
    res = client.post(
        "/api/incidents",
        json={"sector_id": "SEC_01", "type": "medical", "severity": "critical", "description": "Pilgrim collapsed"},
        headers=operator_headers,
    )
    assert res.status_code == 201
    incident = res.json()
    assert incident["status"] == "open"

    res = client.patch(f"/api/incidents/{incident['id']}", json={"status": "resolved"}, headers=operator_headers)
    assert res.json()["status"] == "resolved"

    listed = client.get("/api/incidents?status=resolved", headers=viewer_headers).json()
    assert any(i["id"] == incident["id"] for i in listed)

    res = client.post(
        "/api/dispatch-ambulance",
        json={"incident_sector_id": "SEC_01", "incident_id": incident["id"]},
        headers=operator_headers,
    )
    assert res.status_code == 200


def test_incident_validation(client, operator_headers):
    bad_type = {"sector_id": "SEC_01", "type": "alien", "severity": "low"}
    assert client.post("/api/incidents", json=bad_type, headers=operator_headers).status_code == 422
    bad_sector = {"sector_id": "SEC_77", "type": "fire", "severity": "low"}
    assert client.post("/api/incidents", json=bad_sector, headers=operator_headers).status_code == 422
    assert (
        client.patch("/api/incidents/999999", json={"status": "resolved"}, headers=operator_headers).status_code == 404
    )


# ----------------------------------------------------------------- missing persons
def test_missing_person_flow(client, operator_headers, viewer_headers):
    res = client.post(
        "/api/missing-persons",
        json={
            "name": "Rameshwar Prasad",
            "age": 68,
            "home_city": "Varanasi",
            "last_seen_sector_id": "SEC_02",
            "contact_phone": "+91 98765 43210",
        },
        headers=operator_headers,
    )
    assert res.status_code == 201, res.text
    person = res.json()
    assert person["status"] == "missing"

    found = client.get("/api/missing-persons?q=varanasi", headers=viewer_headers).json()
    assert [p["id"] for p in found] == [person["id"]]
    assert client.get(f"/api/missing-persons?q={person['id']}", headers=viewer_headers).json()[0]["id"] == person["id"]

    res = client.patch(
        f"/api/missing-persons/{person['id']}",
        json={"status": "located", "current_location": "Sector 5 help desk"},
        headers=operator_headers,
    )
    assert res.json()["status"] == "located"

    res = client.post("/api/missing-persons", json={"name": "X", "contact_phone": "call me"}, headers=operator_headers)
    assert res.status_code == 422


# ----------------------------------------------------------------- alerts, roads, privacy
def _open_alerts(client, headers):
    return client.get("/api/alerts", headers=headers).json()


def test_critical_alert_raised_acknowledged_and_resolved(client, operator_headers, viewer_headers):
    set_sector(client, operator_headers, "SEC_04", crowd=50000)  # 12,000 m2 -> 4.17/m2
    alert = next(
        a for a in _open_alerts(client, viewer_headers) if a["sector_id"] == "SEC_04" and a["kind"] == "CROWD_CRITICAL"
    )
    assert alert["severity"] == "critical" and alert["acknowledged_at"] is None

    assert client.post(f"/api/alerts/{alert['id']}/acknowledge", headers=viewer_headers).status_code == 403
    res = client.post(f"/api/alerts/{alert['id']}/acknowledge", headers=operator_headers)
    assert res.json()["acknowledged_at"] is not None

    set_sector(client, operator_headers, "SEC_04", crowd=47000)  # 3.9/m2: above clearing level, stays open
    assert any(a["id"] == alert["id"] for a in _open_alerts(client, viewer_headers))
    set_sector(client, operator_headers, "SEC_04", crowd=3000)
    assert not any(a["id"] == alert["id"] for a in _open_alerts(client, viewer_headers))


def test_early_warning_from_rising_trend(client, operator_headers, viewer_headers):
    # SEC_02: 250 m2, critical at 1,000 people. +60 every 36 s = 100/min, at 500 now -> about 5 minutes to critical.
    from backend.db import SessionLocal
    from backend.models import SectorReading

    with SessionLocal() as db:  # isolate the trend from readings written by earlier tests
        db.query(SectorReading).filter(SectorReading.sector_id == "SEC_02").delete()
        db.commit()
    now = datetime.now(UTC)
    readings = [
        {
            "sector_id": "SEC_02",
            "current_crowd": 260 + 60 * i,
            "fever_cases": 0,
            "dehydration_cases": 0,
            "water_bod_mg_l": 2.0,
            "recorded_at": (now - timedelta(minutes=(4 - i) * 0.6)).isoformat(),
        }
        for i in range(5)
    ]
    assert client.post("/api/sector-readings", json={"readings": readings}, headers=operator_headers).status_code == 202
    sector = next(
        s
        for s in client.get("/api/kumbh-live-telemetry", headers=viewer_headers).json()["sectors"]
        if s["sector_id"] == "SEC_02"
    )
    assert sector["risk_status"] != "RED_ALERT"
    assert sector["inflow_per_min"] == pytest.approx(100, abs=1)
    assert sector["minutes_to_critical"] == pytest.approx(5.0, abs=0.5)
    assert any(
        a["sector_id"] == "SEC_02" and a["kind"] == "CROWD_EARLY_WARNING" for a in _open_alerts(client, viewer_headers)
    )


def test_bio_alert_uses_rate_and_skips_hospital(client, operator_headers, viewer_headers):
    set_sector(client, operator_headers, "SEC_03", crowd=2000, fever=40)  # 20 per 1,000
    set_sector(client, operator_headers, "SEC_05", crowd=500, fever=60)  # hospital: expected
    kinds = {(a["sector_id"], a["kind"]) for a in _open_alerts(client, viewer_headers)}
    assert ("SEC_03", "BIO_CLUSTER") in kinds
    assert ("SEC_05", "BIO_CLUSTER") not in kinds


def test_closed_road_changes_route(client, operator_headers):
    for sid, crowd in [("SEC_01", 500), ("SEC_02", 100), ("SEC_03", 500), ("SEC_05", 100), ("SEC_06", 500)]:
        set_sector(client, operator_headers, sid, crowd=crowd)
    roads = client.get("/api/roads", headers=operator_headers).json()
    direct = next(r for r in roads if {r["sector_a"], r["sector_b"]} == {"SEC_01", "SEC_05"})
    assert client.post(
        "/api/dispatch-ambulance", json={"incident_sector_id": "SEC_01"}, headers=operator_headers
    ).json()["green_corridor_path"] == ["SEC_01", "SEC_05"]

    res = client.patch(f"/api/roads/{direct['id']}", json={"is_open": False}, headers=operator_headers)
    assert res.json()["is_open"] is False
    path = client.post(
        "/api/dispatch-ambulance", json={"incident_sector_id": "SEC_01"}, headers=operator_headers
    ).json()["green_corridor_path"]
    assert path[0] == "SEC_01" and path[-1] == "SEC_05" and len(path) == 3
    client.patch(f"/api/roads/{direct['id']}", json={"is_open": True}, headers=operator_headers)


def test_viewers_see_masked_phone_numbers(client, operator_headers, viewer_headers):
    client.post(
        "/api/missing-persons", json={"name": "Mask Test", "contact_phone": "+91 98765 43210"}, headers=operator_headers
    )
    as_viewer = client.get("/api/missing-persons?q=Mask Test", headers=viewer_headers).json()[0]
    as_operator = client.get("/api/missing-persons?q=Mask Test", headers=operator_headers).json()[0]
    assert as_viewer["contact_phone"] == "•••••210"
    assert as_operator["contact_phone"] == "+91 98765 43210"


def test_timestamps_are_utc_aware(client, operator_headers):
    res = client.post(
        "/api/incidents", json={"sector_id": "SEC_01", "type": "other", "severity": "low"}, headers=operator_headers
    )
    created = res.json()["created_at"]
    assert created.endswith("Z") or created.endswith("+00:00"), created
    listed = client.get("/api/incidents", headers=operator_headers).json()[0]["created_at"]
    assert listed.endswith("Z") or listed.endswith("+00:00"), listed
