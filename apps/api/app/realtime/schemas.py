"""JSON-схемы control-канала WebSocket (presence, awareness, ошибки)."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, RootModel

from app.shared.types import BoardRole

# --- client → server ---


class CursorMoved(BaseModel):
    type: Literal["cursor.moved"] = "cursor.moved"
    x: float = Field(ge=-1_000_000, le=1_000_000)
    y: float = Field(ge=-1_000_000, le=1_000_000)


class AwarenessSet(BaseModel):
    type: Literal["awareness.set"] = "awareness.set"
    selection: list[str] = Field(default_factory=list, max_length=200)
    tool: str = Field(default="", max_length=32)


class Ping(BaseModel):
    type: Literal["ping"] = "ping"


ClientMessage = RootModel[Annotated[CursorMoved | AwarenessSet | Ping, Field(discriminator="type")]]


# --- server → client ---


class PeerInfo(BaseModel):
    user_id: UUID
    name: str
    color: str  # hex без #


class Welcome(BaseModel):
    type: Literal["welcome"] = "welcome"
    user_id: UUID
    role: BoardRole
    peers: list[PeerInfo]
    snapshot_version: int


class PresenceJoin(BaseModel):
    type: Literal["presence.join"] = "presence.join"
    user_id: UUID
    name: str
    color: str


class PresenceLeave(BaseModel):
    type: Literal["presence.leave"] = "presence.leave"
    user_id: UUID


class PresenceCursor(BaseModel):
    type: Literal["presence.cursor"] = "presence.cursor"
    user_id: UUID
    x: float
    y: float


class RoleChanged(BaseModel):
    type: Literal["role.changed"] = "role.changed"
    new_role: BoardRole


class WsError(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str