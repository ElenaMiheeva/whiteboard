"""ORM-модели доски и снапшотов."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db import Base

if TYPE_CHECKING:
    from app.auth.models import User
    from app.members.models import BoardMember


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), init=False)
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), init=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)

    owner: Mapped["User"] = relationship(back_populates="owned_boards", init=False)
    members: Mapped[list["BoardMember"]] = relationship(
        back_populates="board",
        cascade="all, delete-orphan",
        default_factory=list,
        init=False,
    )
    snapshot: Mapped["BoardSnapshot | None"] = relationship(
        back_populates="board",
        cascade="all, delete-orphan",
        default=None,
        init=False,
        uselist=False,
    )


class BoardSnapshot(Base):
    __tablename__ = "board_snapshots"

    board_id: Mapped[UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), primary_key=True
    )
    ydoc_state: Mapped[bytes] = mapped_column(LargeBinary)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), init=False
    )

    board: Mapped[Board] = relationship(back_populates="snapshot", init=False)