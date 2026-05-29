"""REST-эндпоинты boards."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.boards.schemas import BoardCreateRequest, BoardDTO, BoardRenameRequest
from app.boards.service import BoardsService
from app.shared.db import get_db

router = APIRouter()


@router.get("", response_model=list[BoardDTO])
async def list_boards(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BoardDTO]:
    return await BoardsService(db).list_for_user(user)


@router.post("", response_model=BoardDTO, status_code=status.HTTP_201_CREATED)
async def create_board(
    payload: BoardCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardDTO:
    svc = BoardsService(db)
    board = await svc.create(user, payload.title)
    from app.shared.types import BoardRole

    return BoardDTO(
        id=board.id,
        title=board.title,
        owner_id=board.owner_id,
        role=BoardRole.OWNER,
        created_at=board.created_at,
        updated_at=board.updated_at,
    )


@router.get("/{board_id}", response_model=BoardDTO)
async def get_board(
    board_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardDTO:
    board, role = await BoardsService(db).get_with_role(user, board_id)
    return BoardDTO(
        id=board.id,
        title=board.title,
        owner_id=board.owner_id,
        role=role,
        created_at=board.created_at,
        updated_at=board.updated_at,
    )


@router.patch("/{board_id}", response_model=BoardDTO)
async def rename_board(
    board_id: UUID,
    payload: BoardRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardDTO:
    svc = BoardsService(db)
    board = await svc.rename(user, board_id, payload.title)
    _, role = await svc.get_with_role(user, board_id)
    return BoardDTO(
        id=board.id,
        title=board.title,
        owner_id=board.owner_id,
        role=role,
        created_at=board.created_at,
        updated_at=board.updated_at,
    )


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_board(
    board_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await BoardsService(db).delete(user, board_id)