"""RBAC-dependency: require_role(board_id, at_least=...)."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.members.service import MembersService
from app.shared.db import get_db
from app.shared.types import BoardRole


def require_role(at_least: BoardRole) -> Callable[..., Coroutine[Any, Any, BoardRole]]:
    """Фабрика dependency, проверяющая что у пользователя на доске роль ≥ at_least.

    Использование в роуте:
        @router.post("/{board_id}/...")
        async def handler(
            board_id: UUID,
            role: BoardRole = Depends(require_role(BoardRole.EDITOR)),
        ):
            ...
    """

    async def _dep(
        board_id: UUID,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> BoardRole:
        return await MembersService(db).require_role(board_id, user.id, at_least=at_least)

    return _dep