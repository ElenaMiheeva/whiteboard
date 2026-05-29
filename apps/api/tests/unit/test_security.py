"""Юнит-тесты Argon2 + JWT."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest

from app.shared.errors import TokenExpired, TokenInvalid


def setup_module() -> None:
    os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-1234")
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/db")
    from app.config import get_settings

    get_settings.cache_clear()  # type: ignore[attr-defined]


def test_password_hash_and_verify() -> None:
    from app.auth.security import hash_password, verify_password

    h = hash_password("Password123!")
    assert h != "Password123!"
    assert verify_password("Password123!", h)
    assert not verify_password("wrong", h)


def test_jwt_roundtrip() -> None:
    from app.auth.security import decode_access_token, issue_access_token

    user_id = uuid4()
    token, exp = issue_access_token(user_id)
    payload = decode_access_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["typ"] == "access"


def test_jwt_invalid_signature_raises() -> None:
    from app.auth.security import decode_access_token

    with pytest.raises(TokenInvalid):
        decode_access_token("not.a.token")


def test_jwt_expired_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Подменяем TTL на отрицательный, выдаём токен — он должен быть просрочен."""
    from app.auth import security

    monkeypatch.setattr(
        security.get_settings(), "jwt_access_ttl_minutes", -1, raising=False
    )
    token, _ = security.issue_access_token(uuid4())
    with pytest.raises(TokenExpired):
        security.decode_access_token(token)