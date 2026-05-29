"""Pydantic-схемы boards."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.types import BoardRole


class BoardCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class BoardRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class BoardDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    owner_id: UUID
    role: BoardRole
    created_at: datetime
    updated_at: datetime