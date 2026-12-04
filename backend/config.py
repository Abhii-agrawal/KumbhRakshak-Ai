"""Application settings, loaded from environment variables (prefix ``KR_``) or a ``.env`` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

_DEV_JWT_SECRET = "dev-only-insecure-secret-change-me-in-production"  # noqa: S105 - rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "production", "test"] = "development"

    # Database: SQLite by default, any SQLAlchemy URL works (e.g. postgresql+psycopg://...)
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'kumbhrakshak.db').as_posix()}"
    auto_migrate: bool = True

    # Authentication
    jwt_secret: SecretStr = SecretStr(_DEV_JWT_SECRET)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480  # one control-room shift
    admin_username: str = "admin"
    admin_password: SecretStr | None = None
    login_rate_limit_per_minute: int = 10

    # HTTP
    cors_origins: str = ""  # comma-separated; empty = same-origin only
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    # Simulation (stands in for real sensor feeds until they are connected)
    simulation_enabled: bool = True
    simulation_interval_seconds: float = 3.0
    reading_retention_hours: int = 24
    closed_case_retention_days: int = 30  # reunited missing-person reports are deleted after this

    seed_csv: Path = BACKEND_DIR / "kumbh_data.csv"

    # Logging
    log_level: str = "INFO"
    log_json: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _check_production_safety(self) -> Settings:
        if self.is_production:
            secret = self.jwt_secret.get_secret_value()
            if secret == _DEV_JWT_SECRET or len(secret) < 32:
                raise ValueError("KR_JWT_SECRET must be set to a random value of at least 32 characters in production")
            if "*" in self.cors_origin_list:
                raise ValueError("KR_CORS_ORIGINS must not contain '*' in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
