"""AuthService: регистрация, логин, ротация refresh-токенов."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshToken, User
from app.auth.schemas import RegisterRequest, TokenPair
from app.auth.security import (
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    issue_access_token,
    verify_password,
)
from app.config import get_settings
from app.shared.audit import write_audit
from app.shared.errors import EmailAlreadyTaken, InvalidCredentials, TokenInvalid


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # --- регистрация ---

    async def register(self, payload: RegisterRequest) -> User:
        user = User(
            email=payload.email.lower(),
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as e:
            await self.db.rollback()
            raise EmailAlreadyTaken() from e
        await write_audit(
            self.db, action="auth.register", user_id=user.id, meta={"email": user.email}
        )
        return user

    # --- логин ---

    async def authenticate(self, email: str, password: str) -> User:
        stmt = select(User).where(User.email == email.lower())
        user = (await self.db.execute(stmt)).scalar_one_or_none()
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentials()
        return user

    # --- токены ---

    async def issue_token_pair(self, user_id: UUID) -> TokenPair:
        settings = get_settings()
        access_token, access_expires = issue_access_token(user_id)
        refresh_plain = generate_refresh_token()
        refresh_expires = datetime.now(UTC) + timedelta(days=settings.jwt_refresh_ttl_days)

        self.db.add(
            RefreshToken(
                user_id=user_id,
                token_hash=hash_refresh_token(refresh_plain),
                expires_at=refresh_expires,
            )
        )
        return TokenPair(
            access_token=access_token,
            access_expires_at=access_expires,
            refresh_token=refresh_plain,
            refresh_expires_at=refresh_expires,
        )

    async def rotate_refresh(self, refresh_plain: str) -> tuple[User, TokenPair]:
        token_hash = hash_refresh_token(refresh_plain)
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        rt = (await self.db.execute(stmt)).scalar_one_or_none()
        if rt is None or rt.revoked_at is not None:
            raise TokenInvalid("Refresh token not found or revoked")
        if rt.expires_at < datetime.now(UTC):
            raise TokenInvalid("Refresh token expired")

        # отзываем старый и выдаём новый — rotation
        rt.revoked_at = datetime.now(UTC)
        user = await self.db.get(User, rt.user_id)
        if user is None:
            raise TokenInvalid("User no longer exists")
        new_pair = await self.issue_token_pair(user.id)
        return user, new_pair

    async def revoke_all_refresh(self, user_id: UUID) -> None:
        from sqlalchemy import update

        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )