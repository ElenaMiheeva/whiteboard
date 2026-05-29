"""Конфигурация приложения. Загружается из .env через pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- общие ---
    app_env: Literal["local", "test", "staging", "prod"] = "local"
    app_debug: bool = False
    app_base_url: str = "http://localhost:8000"
    # URL фронтенда — используется для построения invite_url, password-reset ссылок и пр.
    frontend_url: str = "http://localhost:5173"

    # --- JWT ---
    jwt_secret: SecretStr
    jwt_access_ttl_minutes: int = 15
    jwt_refresh_ttl_days: int = 14
    jwt_algorithm: str = "HS256"

    # --- Postgres ---
    database_url: str
    database_pool_size: int = 10
    database_max_overflow: int = 5

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- CORS ---
    allowed_origins: str = "http://localhost:5173"

    # --- Rate limit ---
    rate_limit_login_per_minute: int = 10
    rate_limit_ws_messages_per_sec: int = 200

    # --- Realtime ---
    ydoc_snapshot_interval_sec: int = 30
    ws_max_frame_bytes: int = 256 * 1024
    ws_idle_timeout_sec: int = 90

    # --- Sentry ---
    sentry_dsn: str | None = None

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]