"""YDocRoom — состояние одной доски в памяти + persistence через snapshot."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID

from pycrdt import Doc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.boards.models import BoardSnapshot
from app.realtime.protocol import (
    SyncMessageType,
    decode_sync_message,
    encode_sync_step_2,
    encode_update,
)
from app.shared.logging import get_logger

logger = get_logger(__name__)


class YDocRoom:
    """Одна доска. Держит pycrdt.Doc, список подписчиков (callable), управляет snapshot.

    Подписчики = коллбеки `async (board_id: UUID, frame: bytes, exclude_token: str | None) -> None`,
    которые WebSocketHandler регистрирует, чтобы рассылать апдейт всем своим клиентам.
    """

    def __init__(self, board_id: UUID) -> None:
        self.board_id = board_id
        self.doc = Doc()
        self.snapshot_version = 0
        self._dirty_since: datetime | None = None
        self._lock = asyncio.Lock()

    async def hydrate(self, db: AsyncSession) -> None:
        stmt = select(BoardSnapshot).where(BoardSnapshot.board_id == self.board_id)
        snap = (await db.execute(stmt)).scalar_one_or_none()
        if snap is not None:
            self.doc.apply_update(snap.ydoc_state)
            self.snapshot_version = snap.version
            logger.info(
                "ydoc.hydrated",
                board_id=str(self.board_id),
                version=snap.version,
                size=len(snap.ydoc_state),
            )

    async def state_as_update(self) -> bytes:
        """Полный стейт документа — отдаётся клиенту в SyncStep2."""
        async with self._lock:
            return self.doc.get_update()

    async def diff_from(self, state_vector: bytes) -> bytes:
        """Diff от стейта клиента — отдаётся в SyncStep2 в ответ на SyncStep1."""
        async with self._lock:
            return self.doc.get_update(state_vector)

    async def apply_client_frame(self, frame: bytes) -> tuple[bytes | None, bytes | None]:
        """Принимает бинарный фрейм от клиента, применяет, возвращает (reply, broadcast).

          - SyncStep1: reply = SyncStep2 с diff для ОТПРАВИТЕЛЯ; broadcast = None.
          - SyncStep2: reply = None; broadcast = Update со всеми новыми данными
            (важно для оффлайн-апдейтов, пришедших клиентом при первом коннекте).
          - Update:    reply = None; broadcast = Update тем же payload.
        """
        msg_type, payload = decode_sync_message(frame)

        if msg_type is SyncMessageType.SYNC_STEP_1:
            diff = await self.diff_from(payload)
            return encode_sync_step_2(diff), None

        if msg_type is SyncMessageType.SYNC_STEP_2:
            async with self._lock:
                self.doc.apply_update(payload)
                self._dirty_since = self._dirty_since or datetime.now(UTC)
            # Если клиент прислал стейт, неизвестный другим, нужно его разослать.
            # Слать payload как-есть достаточно: применение идемпотентно
            # (повторный apply того же update — no-op).
            return None, encode_update(payload)

        if msg_type is SyncMessageType.UPDATE:
            async with self._lock:
                self.doc.apply_update(payload)
                self._dirty_since = self._dirty_since or datetime.now(UTC)
            return None, encode_update(payload)

        return None, None

    def needs_snapshot(self, interval_sec: int) -> bool:
        if self._dirty_since is None:
            return False
        return (datetime.now(UTC) - self._dirty_since).total_seconds() >= interval_sec

    async def persist(self, db: AsyncSession) -> int:
        """Сохраняет текущее состояние Y.Doc в Postgres. Возвращает новую версию."""
        async with self._lock:
            state = self.doc.get_update()
            self._dirty_since = None

        stmt = select(BoardSnapshot).where(BoardSnapshot.board_id == self.board_id)
        snap = (await db.execute(stmt)).scalar_one_or_none()
        new_version = (snap.version + 1) if snap else 1
        if snap is None:
            db.add(BoardSnapshot(board_id=self.board_id, ydoc_state=state, version=new_version))
        else:
            snap.ydoc_state = state
            snap.version = new_version
        self.snapshot_version = new_version
        logger.info(
            "ydoc.persisted",
            board_id=str(self.board_id),
            version=new_version,
            size=len(state),
        )
        return new_version