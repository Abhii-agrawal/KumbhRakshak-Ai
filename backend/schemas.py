"""Request and response models."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["viewer", "operator", "admin"]
IncidentType = Literal["medical", "crowd_crush", "fire", "bio_hazard", "drowning", "missing_person", "other"]
Severity = Literal["low", "medium", "high", "critical"]
IncidentStatus = Literal["open", "acknowledged", "resolved"]
MissingStatus = Literal["missing", "located", "reunited"]

SECTOR_ID_PATTERN = r"^[A-Za-z0-9_\-]{1,16}$"


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(ORMModel):
    id: int
    username: str
    full_name: str
    role: Role
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.\-]+$")
    full_name: str = Field(default="", max_length=128)
    password: str = Field(min_length=12, max_length=256)
    role: Role = "operator"


# ---------------------------------------------------------------- telemetry
class SectorReadingIn(BaseModel):
    sector_id: str = Field(pattern=SECTOR_ID_PATTERN)
    current_crowd: int = Field(ge=0, le=10_000_000)
    fever_cases: int = Field(ge=0, le=1_000_000)
    dehydration_cases: int = Field(ge=0, le=1_000_000)
    water_bod_mg_l: float = Field(ge=0, le=100)
    recorded_at: datetime | None = None

    @field_validator("recorded_at")
    @classmethod
    def _not_in_future(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return v
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        if v > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("recorded_at is in the future")
        return v


class SectorReadingBatch(BaseModel):
    readings: list[SectorReadingIn] = Field(min_length=1, max_length=500)


class SectorReadingOut(ORMModel):
    sector_id: str
    recorded_at: datetime
    source: str
    current_crowd: int
    fever_cases: int
    dehydration_cases: int
    water_bod_mg_l: float
    occupancy_pct: float
    risk_status: str


# ---------------------------------------------------------------- dispatch
class DispatchAmbulanceRequest(BaseModel):
    incident_sector_id: str = Field(pattern=SECTOR_ID_PATTERN, examples=["SEC_01"])
    incident_id: int | None = None

    @field_validator("incident_sector_id")
    @classmethod
    def _normalise(cls, v: str) -> str:
        return v.strip().upper()


class AmbulanceRouteResponse(BaseModel):
    dispatch_id: int
    status: str
    incident_sector: str
    incident_sector_name: str
    destination: str
    destination_name: str
    green_corridor_path: list[str]
    green_corridor_sector_names: list[str]
    estimated_eta_minutes: float
    route_distance_km: float
    bypassed_red_zones: list[str]
    bypassed_red_zone_names: list[str]
    path_hops: int
    corridor_cleared: bool
    timestamp: datetime


class DispatchOut(ORMModel):
    id: int
    incident_id: int | None
    origin_sector_id: str
    destination_sector_id: str
    path: list[str]
    bypassed_red_zones: list[str]
    eta_minutes: float
    status: str
    created_at: datetime


# ---------------------------------------------------------------- incidents
class IncidentCreate(BaseModel):
    sector_id: str = Field(pattern=SECTOR_ID_PATTERN)
    type: IncidentType
    severity: Severity
    description: str = Field(default="", max_length=2000)


class IncidentUpdate(BaseModel):
    status: IncidentStatus | None = None
    severity: Severity | None = None
    description: str | None = Field(default=None, max_length=2000)


class IncidentOut(ORMModel):
    id: int
    sector_id: str
    type: str
    severity: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- missing persons
class MissingPersonCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    age: int | None = Field(default=None, ge=0, le=130)
    home_city: str = Field(default="", max_length=128)
    last_seen_sector_id: str | None = Field(default=None, pattern=SECTOR_ID_PATTERN)
    contact_phone: str = Field(min_length=6, max_length=32, pattern=r"^[0-9+\-\s()]+$")
    description: str = Field(default="", max_length=2000)


class MissingPersonUpdate(BaseModel):
    status: MissingStatus | None = None
    current_location: str | None = Field(default=None, max_length=256)


class MissingPersonOut(ORMModel):
    id: int
    name: str
    age: int | None
    home_city: str
    last_seen_sector_id: str | None
    contact_phone: str
    description: str
    status: str
    current_location: str
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- alerts & roads
class AlertOut(ORMModel):
    id: int
    sector_id: str
    kind: str
    severity: str
    message: str
    created_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None


class RoadOut(ORMModel):
    id: int
    sector_a: str
    sector_b: str
    distance_km: float
    base_minutes: float
    is_open: bool


class RoadUpdate(BaseModel):
    is_open: bool
