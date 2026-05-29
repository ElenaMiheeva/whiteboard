"""ORM-модели членства и инвайтов."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db import Base
from app.shared.types import BoardRole

if TYPE_CHECKING:
    from app.auth.models import User
    from app.boards.models import Board


class BoardMember(Base):
    __tablename__ = "board_members"

    board_id: Mapped[UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[BoardRole] = mapped_column(
        SAEnum(BoardRole, name="board_role", native_enum=True),
    )
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now(), init=False)

    board: Mapped["Board"] = relationship(back_populates="members", init=False)
    user: Mapped["User"] = relationship(back_populates="memberships", init=False)


class BoardInvite(Base):
    __tablename__ = "board_invites"

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid4)
    board_id: Mapped[UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[BoardRole] = mapped_column(
        SAEnum(BoardRole, name="board_role", native_enum=True, create_type=False),
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(254), default=None)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), init=False)
