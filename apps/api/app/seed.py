"""Сидер тестовых данных.

Запуск: `python -m app.seed` (внутри контейнера api).

Создаёт:
- 5 пользователей (alice/bob/carol/dave/erin), пароль одинаковый: Password123!
- 10 досок (по 2 у каждого пользователя)
- На каждой доске владелец + 2-3 случайных участника с разными ролями
- 20-50 фигур на доску — сериализованных через pycrdt в BoardSnapshot
"""

from __future__ import annotations

import asyncio
import random
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pycrdt import Array, Doc, Map
from sqlalchemy import delete

from app.auth.models import RefreshToken, User
from app.auth.security import hash_password
from app.boards.models import Board, BoardSnapshot
from app.members.models import BoardInvite, BoardMember
from app.shared.audit import AuditLog
from app.shared.db import get_sessionmaker
from app.shared.types import BoardRole

USERS = [
    ("alice@example.com", "Alice"),
    ("bob@example.com", "Bob"),
    ("carol@example.com", "Carol"),
    ("dave@example.com", "Dave"),
    ("erin@example.com", "Erin"),
]
SEED_PASSWORD = "Password123!"  # noqa: S105 — фикстура для dev


def _make_random_shapes(count: int) -> bytes:
    """Сериализует Y.Doc с `count` случайными фигурами."""
    doc = Doc()
    shapes = doc.get("shapes", type=Map)
    types = ["rect", "ellipse", "line", "arrow", "pen", "text", "sticker"]
    shape_ids: list[str] = []
    for _ in range(count):
        shape_id = uuid4().hex
        shape_type = random.choice(types)
        initial: dict[str, object] = {
            "id": shape_id,
            "type": shape_type,
            "x": random.uniform(0, 1000),
            "y": random.uniform(0, 1000),
            "w": random.uniform(40, 240),
            "h": random.uniform(40, 240),
            "rotation": random.choice([0, 0, 0, 90]),
            "fill": random.choice(
                ["#fbbf24", "#34d399", "#60a5fa", "#f472b6", "#a78bfa"]
            ),
            "z": random.randint(0, 100),
        }
        if shape_type == "text":
            initial["text"] = random.choice(["TODO", "Idea", "Risk", "Question", "MVP"])
            initial["fontSize"] = 16
        shapes[shape_id] = Map(initial)
        shape_ids.append(shape_id)

    # Дополнительный список для z-order (демонстрация Array CRDT)
    order = doc.get("z_order", type=Array)
    for sid in shape_ids:
        order.append(sid)

    return doc.get_update()


async def main() -> None:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as db:
        # очистка (порядок важен из-за FK)
        for table in (AuditLog, BoardInvite, BoardSnapshot, BoardMember, Board, RefreshToken, User):
            await db.execute(delete(table))
        await db.flush()

        users: list[User] = []
        for email, name in USERS:
            u = User(
                email=email,
                password_hash=hash_password(SEED_PASSWORD),
                display_name=name,
            )
            db.add(u)
            users.append(u)
        await db.flush()

        # 10 досок: по 2 у каждого
        for owner in users:
            for i in range(2):
                board = Board(owner_id=owner.id, title=f"{owner.display_name}'s board #{i + 1}")
                db.add(board)
                await db.flush()

                # сидер фигур
                snap_state = _make_random_shapes(random.randint(20, 50))
                db.add(BoardSnapshot(board_id=board.id, ydoc_state=snap_state, version=1))

                # владелец как OWNER
                db.add(
                    BoardMember(board_id=board.id, user_id=owner.id, role=BoardRole.OWNER)
                )
                # 2-3 случайных участника
                others = [u for u in users if u.id != owner.id]
                random.shuffle(others)
                for invited in others[: random.randint(2, 3)]:
                    role = random.choice([BoardRole.EDITOR, BoardRole.VIEWER])
                    db.add(
                        BoardMember(board_id=board.id, user_id=invited.id, role=role)
                    )

                # один активный инвайт по ссылке для каждой первой доски владельца
                if i == 0:
                    db.add(
                        BoardInvite(
                            board_id=board.id,
                            role=BoardRole.EDITOR,
                            token=secrets.token_urlsafe(32),
                            email=None,
                            expires_at=datetime.now(UTC) + timedelta(days=7),
                        )
                    )

        await db.commit()
        print(f"seeded {len(users)} users and {len(users) * 2} boards.")  # noqa: T201
        print(f"login any user with password: {SEED_PASSWORD}")  # noqa: T201


if __name__ == "__main__":
    asyncio.run(main())