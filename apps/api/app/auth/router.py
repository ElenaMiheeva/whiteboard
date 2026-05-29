"""REST-эндпоинты auth."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.auth.schemas import (
    LoginRequest,
    LoginResponse,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    UserDTO,
)
from app.auth.service import AuthService
from app.config import get_settings
from app.shared.audit import write_audit
from app.shared.db import get_db
from app.shared.ratelimit import check_rate_limit, client_ip

router = APIRouter()


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    settings = get_settings()
    await check_rate_limit(
        key=f"register:{client_ip(request)}",
        limit=settings.rate_limit_login_per_minute,
        window_sec=60,
    )
    svc = AuthService(db)
    user = await svc.register(payload)
    tokens = await svc.issue_token_pair(user.id)
    return LoginResponse(user=UserDTO.model_validate(user), tokens=tokens)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    settings = get_settings()
    await check_rate_limit(
        key=f"login:{client_ip(request)}",
        limit=settings.rate_limit_login_per_minute,
        window_sec=60,
    )
    svc = AuthService(db)
    user = await svc.authenticate(payload.email, payload.password)
    tokens = await svc.issue_token_pair(user.id)
    await write_audit(db, action="auth.login", user_id=user.id)
    return LoginResponse(user=UserDTO.model_validate(user), tokens=tokens)


@router.post("/refresh", response_model=LoginResponse)
async def refresh(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    svc = AuthService(db)
    user, tokens = await svc.rotate_refresh(payload.refresh_token)
    return LoginResponse(user=UserDTO.model_validate(user), tokens=tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    svc = AuthService(db)
    await svc.revoke_all_refresh(user.id)
    await write_audit(db, action="auth.logout", user_id=user.id)


@router.post("/password-reset", status_code=status.HTTP_202_ACCEPTED)
async def password_reset(
    payload: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Заглушка: реальную отправку писем не делаем (см. промпт). В audit пишем попытку."""
    await write_audit(db, action="auth.password_reset_requested", meta={"email": payload.email})
    return {"status": "if-account-exists-email-was-sent"}


@router.get("/me", response_model=UserDTO)
async def me(user: User = Depends(get_current_user)) -> UserDTO:
    return UserDTO.model_validate(user)