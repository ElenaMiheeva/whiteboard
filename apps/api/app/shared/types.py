"""Доменные enum'ы и общие типы."""

from __future__ import annotations

import enum


class BoardRole(str, enum.Enum):
    OWNER = "OWNER"
    EDITOR = "EDITOR"
    VIEWER = "VIEWER"

    @property
    def can_edit(self) -> bool:
        return self in {BoardRole.OWNER, BoardRole.EDITOR}

    @property
    def can_manage_board(self) -> bool:
        return self is BoardRole.OWNER

    def at_least(self, other: "BoardRole") -> bool:
        order = {BoardRole.VIEWER: 0, BoardRole.EDITOR: 1, BoardRole.OWNER: 2}
        return order[self] >= order[other]