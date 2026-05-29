"""MembersService: участники доски, инвайты, смена ролей."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.boards.models import Board
from app.config import get_settings
from app.members.models import BoardInvite, BoardMember
from app.members.schemas import InviteDTO, MemberDTO
from app.shared.audit import write_audit
from app.shared.errors import (
    BoardAccessDenied,
    BoardNotFound,
    CannotDemoteSelf,
    Conflict,
    NotFound,
)
from app.shared.types import BoardRole


class MembersService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # --- проверка прав ---

    async def get_role(self, board_id: UUID, user_id: UUID) -> BoardRole | None:
        stmt = select(BoardMember.role).where(
            BoardMember.board_id == board_id, BoardMember.user_id == user_id
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def require_role(
        self, board_id: UUID, user_id: UUID, *, at_least: BoardRole
    ) -> BoardRole:
        role = await self.get_role(board_id, user_id)
        if role is None:
            raise BoardNotFound()
        if not role.at_least(at_least):
            raise BoardAccessDenied()
        return role

    # --- список участников ---

    async def list_members(self, actor: User, board_id: UUID) -> list[MemberDTO]:
        await self.require_role(board_id, actor.id, at_least=BoardRole.VIEWER)
        stmt = (
            select(BoardMember, User)
            .join(User, User.id == BoardMember.user_id)
            .where(BoardMember.board_id == board_id)
            .order_by(BoardMember.joined_at)
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            MemberDTO(
                user_id=u.id,
                email=u.email,
                display_name=u.display_name,
                role=m.role,
                joined_at=m.joined_at,
            )
            for m, u in rows
        ]

    # --- смена роли ---

    async def change_role(
        self,
        actor: User,
        board_id: UUID,
        target_user_id: UUID,
        new_role: BoardRole,
    ) -> MemberDTO:
        await self.require_role(board_id, actor.id, at_least=BoardRole.OWNER)

        # владелец не может понизить сам себя — иначе доска осталась бы без OWNER
        if actor.id == target_user_id and new_role is not BoardRole.OWNER:
            raise CannotDemoteSelf()

        stmt = select(BoardMember).where(
            BoardMember.board_id == board_id, BoardMember.user_id == target_user_id
        )
        member = (await self.db.execute(stmt)).scalar_one_or_none()
        if member is None:
            raise NotFound("Member not found")

        # передача владения = OWNER -> другой человек, текущий понижается до EDITOR
        if new_role is BoardRole.OWNER and actor.id != target_user_id:
            actor_member_stmt = select(BoardMember).where(
                BoardMember.board_id == board_id, BoardMember.user_id == actor.id
            )
            actor_member = (await self.db.execute(actor_member_stmt)).scalar_one()
            actor_member.role = BoardRole.EDITOR
            board = await self.db.get(Board, board_id)
            assert board is not None
            board.owner_id = target_user_id

        member.role = new_role
        user = await self.db.get(User, target_user_id)
        assert user is not None
        await write_audit(
            self.db,
            action="member.role_changed",
            user_id=actor.id,
            meta={
                "board_id": str(board_id),
                "target_user_id": str(target_user_id),
                "new_role": new_role.value,
            },
        )
        return MemberDTO(
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=member.role,
            joined_at=member.joined_at,
        )

    async def remove_member(self, actor: User, board_id: UUID, target_user_id: UUID) -> None:
        await self.require_role(board_id, actor.id, at_least=BoardRole.OWNER)
        if actor.id == target_user_id:
            raise CannotDemoteSelf("Owner cannot remove themselves")
        stmt = select(BoardMember).where(
            BoardMember.board_id == board_id, BoardMember.user_id == target_user_id
        )
        member = (await self.db.execute(stmt)).scalar_one_or_none()
        if member is None:
            raise NotFound("Member not found")
        await self.db.delete(member)
        await write_audit(
            self.db,
            action="member.removed",
            user_id=actor.id,
            meta={"board_id": str(board_id), "target_user_id": str(target_user_id)},
        )

    # --- инвайты ---

    async def create_invite(
        self,
        actor: User,
        board_id: UUID,
        role: BoardRole,
        email: str | None,
        ttl_hours: int,
    ) -> InviteDTO:
        await self.require_role(board_id, actor.id, at_least=BoardRole.OWNER)
        if role is BoardRole.OWNER:
            raise BoardAccessDenied("Cannot invite as OWNER; use role transfer instead")
        token = secrets.token_urlsafe(32)
        invite = BoardInvite(
            board_id=board_id,
            role=role,
            token=token,
            email=email.lower() if email else None,
            expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
        )
        self.db.add(invite)
        await self.db.flush()
        await write_audit(
            self.db,
            action="invite.created",
            user_id=actor.id,
            meta={"board_id": str(board_id), "role": role.value, "email": email},
        )
        base = get_settings().frontend_url.rstrip("/")
        return InviteDTO(
            id=invite.id,
            board_id=board_id,
            role=role,
            email=email,
            token=token,
            invite_url=f"{base}/invites/{token}",
            expires_at=invite.expires_at,
        )

    async def accept_invite(self, actor: User, token: str) -> BoardMember:
        stmt = select(BoardInvite).where(BoardInvite.token == token)
        invite = (await self.db.execute(stmt)).scalar_one_or_none()
        if invite is None:
            raise NotFound("Invite not found")
        if invite.used_at is not None:
            raise Conflict("Invite already used")
        if invite.expires_at < datetime.now(UTC):
            raise Conflict("Invite expired")
        if invite.email is not None and invite.email.lower() != actor.email.lower():
            raise BoardAccessDenied("This invite is for a different email")

        # уже участник?
        existing = await self.get_role(invite.board_id, actor.id)
        if existing is not None:
            invite.used_at = datetime.now(UTC)
            existing_member_stmt = select(BoardMember).where(
                BoardMember.board_id == invite.board_id, BoardMember.user_id == actor.id
            )
            return (await self.db.execute(existing_member_stmt)).scalar_one()

        member = BoardMember(board_id=invite.board_id, user_id=actor.id, role=invite.role)
        self.db.add(member)
        invite.used_at = datetime.now(UTC)
        await write_audit(
            self.db,
            action="invite.accepted",
            user_id=actor.id,
            meta={"board_id": str(invite.board_id), "role": invite.role.value},
        )
        # flush, чтобы последующий запрос в той же транзакции (например, get_with_role)
        # увидел свежее членство.
        await self.db.flush()
        return member