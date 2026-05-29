"""Фикстуры фаззинга: общий авторизованный токен на всю сессию.

Используем тот же `_migrate` / `client` из tests/conftest.py.
Здесь добавляем фикстуру `auth_token` и хук Schemathesis для подстановки заголовка.
"""

from __future__ import annotations

import pytest_asyncio
from httpx import AsyncClient


@pytest_asyncio.fixture(scope="session")
async def fuzz_token(client_session: AsyncClient) -> str:
    """Возвращает access-токен для фаззинга. Регистрирует пользователя один раз."""
    r = await client_session.post(
        "/api/v1/auth/register",
        json={
            "email": "fuzzer@example.com",
            "password": "Password123!fuzz",
            "display_name": "Fuzzer",
        },
    )
    if r.status_code == 409:
        # уже зарегистрирован — логинимся
        r = await client_session.post(
            "/api/v1/auth/login",
            json={"email": "fuzzer@example.com", "password": "Password123!fuzz"},
        )
    assert r.status_code in {200, 201}, r.text
    return str(r.json()["tokens"]["access_token"])


@pytest_asyncio.fixture(scope="session")
async def client_session(_migrate: None) -> AsyncClient:
    """Сессионный AsyncClient — Schemathesis работает синхронно через base_url,
    но нам полезно иметь сессионный клиент для регистрации фаззера один раз."""
    from httpx import ASGITransport
    from app.main import create_app

    app = create_app()
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
