"""REST-эндпоинты members и invites.

Префикс /api/v1/boards назначается в main.py при include_router.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.boards.schemas import BoardDTO
from app.members.schemas import (
    InviteAcceptRequest,
    InviteCreateRequest,
    InviteDTO,
    MemberDTO,
    RoleChangeRequest,
)
from app.members.service import MembersService
from app.shared.db import get_db

router = APIRouter()


@router.get("/{board_id}/members", response_model=list[MemberDTO])
async def list_members(
    board_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MemberDTO]:
    return await MembersService(db).list_members(user, board_id)


@router.patch("/{board_id}/members/{user_id}", response_model=MemberDTO)
async def change_role(
    board_id: UUID,
    user_id: UUID,
    payload: RoleChangeRequest,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemberDTO:
    return await MembersService(db).change_role(actor, board_id, user_id, payload.role)


@router.delete("/{board_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    board_id: UUID,
    user_id: UUID,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await MembersService(db).remove_member(actor, board_id, user_id)


@router.post(
    "/{board_id}/invites",
    response_model=InviteDTO,
    status_code=status.HTTP_201_CREATED,
)
async def create_invite(
    board_id: UUID,
    payload: InviteCreateRequest,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InviteDTO:
    return await MembersService(db).create_invite(
        actor, board_id, payload.role, payload.email, payload.ttl_hours
    )


@router.post("/invites/accept", response_model=BoardDTO, status_code=status.HTTP_201_CREATED)
async def accept_invite(
    payload: InviteAcceptRequest,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardDTO:
    member = await MembersService(db).accept_invite(actor, payload.token)
    # вернём краткую информацию о доске
    from app.boards.service import BoardsService

    board, role = await BoardsService(db).get_with_role(actor, member.board_id)
    return BoardDTO(
        id=board.id,
        title=board.title,
        owner_id=board.owner_id,
        role=role,
        created_at=board.created_at,
        updated_at=board.updated_at,
    )