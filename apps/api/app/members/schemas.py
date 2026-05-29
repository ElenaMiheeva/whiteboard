"""Pydantic-схемы members."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.shared.types import BoardRole


class MemberDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: EmailStr
    display_name: str
    role: BoardRole
    joined_at: datetime


class InviteCreateRequest(BaseModel):
    role: Literal[BoardRole.EDITOR, BoardRole.VIEWER]
    email: EmailStr | None = None
    ttl_hours: int = Field(default=72, ge=1, le=24 * 30)


class InviteDTO(BaseModel):
    id: UUID
    board_id: UUID
    role: BoardRole
    email: EmailStr | None
    token: str
    invite_url: str
    expires_at: datetime


class InviteAcceptRequest(BaseModel):
    token: str = Field(min_length=10, max_length=64)


class RoleChangeRequest(BaseModel):
    role: Literal[BoardRole.EDITOR, BoardRole.VIEWER, BoardRole.OWNER]