"""Auth: регистрация, логин, refresh, RBAC на /me."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers, register_user

pytestmark = pytest.mark.integration


async def test_register_then_login(client: AsyncClient) -> None:
    r = await register_user(client, "u1@example.com")
    assert r["user"]["email"] == "u1@example.com"
    assert r["tokens"]["access_token"]

    r2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "u1@example.com", "password": "Password123!"},
    )
    assert r2.status_code == 200
    assert r2.json()["tokens"]["refresh_token"]


async def test_register_duplicate_email(client: AsyncClient) -> None:
    await register_user(client, "dup@example.com")
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": "dup@example.com", "password": "Password123!", "display_name": "x"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "AUTH_EMAIL_TAKEN"


async def test_login_wrong_password(client: AsyncClient) -> None:
    await register_user(client, "u3@example.com")
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "u3@example.com", "password": "wrong"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


async def test_me_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401


async def test_me_with_valid_token(client: AsyncClient) -> None:
    payload = await register_user(client, "me@example.com")
    r = await client.get("/api/v1/auth/me", headers=await auth_headers(payload))
    assert r.status_code == 200
    assert r.json()["email"] == "me@example.com"


async def test_jwt_tampered_returns_401(client: AsyncClient) -> None:
    payload = await register_user(client, "tampered@example.com")
    bad_token = payload["tokens"]["access_token"][:-5] + "AAAAA"
    r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_token}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] in {"AUTH_TOKEN_INVALID", "AUTH_TOKEN_EXPIRED"}


async def test_refresh_rotation(client: AsyncClient) -> None:
    payload = await register_user(client, "refresh@example.com")
    rt = payload["tokens"]["refresh_token"]
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r.status_code == 200
    new_rt = r.json()["tokens"]["refresh_token"]
    assert new_rt != rt
    # старый больше не работает
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r2.status_code == 401