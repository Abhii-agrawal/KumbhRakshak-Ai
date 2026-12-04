import os
import tempfile
from pathlib import Path

# Configure before the backend package is imported (settings and engine are module-level).
_tmp = Path(tempfile.mkdtemp(prefix="kumbh-test-"))
os.environ.update(
    {
        "KR_ENVIRONMENT": "test",
        "KR_DATABASE_URL": f"sqlite:///{(_tmp / 'test.db').as_posix()}",
        "KR_SIMULATION_ENABLED": "false",
        "KR_ADMIN_USERNAME": "admin",
        "KR_ADMIN_PASSWORD": "test-admin-password",
        "KR_LOGIN_RATE_LIMIT_PER_MINUTE": "1000",
        "KR_FRONTEND_DIST": str(_tmp / "no-frontend"),
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

ADMIN_PASSWORD = "test-admin-password"


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, username, password):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    return _login(client, "admin", ADMIN_PASSWORD)


def _user_headers(client, admin_headers, username, role):
    password = f"{username}-password-123"
    res = client.post(
        "/api/users",
        json={"username": username, "password": password, "role": role},
        headers=admin_headers,
    )
    assert res.status_code in (201, 409), res.text
    return _login(client, username, password)


@pytest.fixture(scope="session")
def operator_headers(client, admin_headers):
    return _user_headers(client, admin_headers, "operator1", "operator")


@pytest.fixture(scope="session")
def viewer_headers(client, admin_headers):
    return _user_headers(client, admin_headers, "viewer1", "viewer")


def set_sector(client, headers, sector_id, crowd, fever=0):
    """Push a sensor reading so a test controls a sector's state."""
    capacity = {s["sector_id"]: s for s in client.get("/api/kumbh-live-telemetry", headers=headers).json()["sectors"]}
    assert sector_id in capacity
    res = client.post(
        "/api/sector-readings",
        json={
            "readings": [
                {
                    "sector_id": sector_id,
                    "current_crowd": crowd,
                    "fever_cases": fever,
                    "dehydration_cases": 0,
                    "water_bod_mg_l": 2.0,
                }
            ]
        },
        headers=headers,
    )
    assert res.status_code == 202, res.text
