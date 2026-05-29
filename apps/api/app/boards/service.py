"""BoardsService: CRUD досок и проверки прав."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.boards.models import Board
from app.boards.schemas import BoardDTO
from app.members.models import BoardMember
from app.shared.audit import write_audit
from app.shared.errors import BoardAccessDenied, BoardNotFound
from app.shared.types import BoardRole


class BoardsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, owner: User, title: str) -> Board:
        board = Board(owner_id=owner.id, title=title.strip())
        self.db.add(board)
        await self.db.flush()
        # владелец автоматически добавляется как OWNER
        self.db.add(BoardMember(board_id=board.id, user_id=owner.id, role=BoardRole.OWNER))
        await write_audit(
            self.db, action="board.created", user_id=owner.id, meta={"board_id": str(board.id)}
        )
        return board

    async def list_for_user(self, user: User) -> list[BoardDTO]:
        stmt = (
            select(Board, BoardMember.role)
            .join(BoardMember, BoardMember.board_id == Board.id)
            .where(BoardMember.user_id == user.id, Board.deleted_at.is_(None))
            .order_by(Board.updated_at.desc())
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            BoardDTO(
                id=b.id,
                title=b.title,
                owner_id=b.owner_id,
                role=role,
                created_at=b.created_at,
                updated_at=b.updated_at,
            )
            for b, role in rows
        ]

    async def get_with_role(self, user: User, board_id: UUID) -> tuple[Board, BoardRole]:
        stmt = (
            select(Board, BoardMember.role)
            .join(BoardMember, BoardMember.board_id == Board.id)
            .where(
                Board.id == board_id,
                Board.deleted_at.is_(None),
                BoardMember.user_id == user.id,
            )
        )
        row = (await self.db.execute(stmt)).first()
        if row is None:
            # не показываем разницы между "доска не существует" и "нет доступа"
            # — иначе возможен IDOR oracle. См. R-3 в разделе 1.
            raise BoardNotFound()
        board, role = row
        return board, role

    async def rename(self, user: User, board_id: UUID, new_title: str) -> Board:
        board, role = await self.get_with_role(user, board_id)
        if not role.can_edit:
            raise BoardAccessDenied()
        board.title = new_title.strip()
        await write_audit(
            self.db, action="board.renamed", user_id=user.id, meta={"board_id": str(board.id)}
        )
        return board

    async def delete(self, user: User, board_id: UUID) -> None:
        board, role = await self.get_with_role(user, board_id)
        if not role.can_manage_board:
            raise BoardAccessDenied()
        board.deleted_at = datetime.now(UTC)
        await write_audit(
            self.db, action="board.deleted", user_id=user.id, meta={"board_id": str(board.id)}
        )