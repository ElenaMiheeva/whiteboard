"""Общие фикстуры pytest.

Тяжёлые фикстуры (Testcontainers Postgres + Redis) **НЕ autouse** — они стартуют только
если конкретный тест явно использует `client` / `db`. Это позволяет:
  - unit-тестам (tests/unit/) обходиться без Docker;
  - запускать unit-тесты внутри api-контейнера (где Docker-socket недоступен);
  - integration / fuzz запускать с хоста или из CI, где Docker есть.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


# --- session-scope containers (только если кто-то запросит) ---


@pytest.fixture(scope="session")
def _postgres() -> Iterator["PostgresContainer"]:  # type: ignore[name-defined]
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine") as pg:
        yield pg


@pytest.fixture(scope="session")
def _redis() -> Iterator["RedisContainer"]:  # type: ignore[name-defined]
    from testcontainers.redis import RedisContainer

    with RedisContainer("redis:7.4-alpine") as r:
        yield r


@pytest.fixture(scope="session")
def _env(_postgres, _redis) -> Iterator[None]:  # type: ignore[no-untyped-def]
    db_url = _postgres.get_connection_url().replace("postgresql+psycopg2", "postgresql+asyncpg")
    os.environ.update(
        {
            "APP_ENV": "test",
            "APP_DEBUG": "true",
            "JWT_SECRET": "test-secret-test-secret-test-secret-1234",
            "DATABASE_URL": db_url,
            "REDIS_URL": (
                f"redis://{_redis.get_container_host_ip()}:{_redis.get_exposed_port(6379)}/0"
            ),
            "ALLOWED_ORIGINS": "http://localhost:5173",
        }
    )
    from app.config import get_settings

    get_settings.cache_clear()  # type: ignore[attr-defined]
    yield


@pytest_asyncio.fixture(scope="session")
async def _migrate(_env: None) -> AsyncIterator[None]:
    from alembic import command
    from alembic.config import Config

    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(cfg, "head")
    yield


@pytest_asyncio.fixture()
async def db(_migrate: None) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(os.environ["DATABASE_URL"], future=True)
    sessionmaker = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with sessionmaker() as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest_asyncio.fixture()
async def client(_migrate: None) -> AsyncIterator[AsyncClient]:
    from app.main import create_app

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# --- helpers (синхронный импорт из тестов) ---


async def register_user(client: AsyncClient, email: str, password: str = "Password123!") -> dict:
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": email.split("@")[0]},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def auth_headers(payload: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {payload['tokens']['access_token']}"}
