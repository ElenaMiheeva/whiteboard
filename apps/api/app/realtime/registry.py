"""YDocRegistry — реестр активных YDocRoom в одном процессе.

Cross-instance broadcast (между uvicorn-инстансами) идёт через Redis pub/sub:
  - канал `board:{board_id}:updates`  — бинарные CRDT-фреймы
  - канал `board:{board_id}:presence` — текстовые presence/control сообщения
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime.ydoc_room import YDocRoom
from app.shared.logging import get_logger
from app.shared.redis import get_redis

logger = get_logger(__name__)

FrameKind = Literal["bin", "text"]
LocalSubscriber = Callable[[FrameKind, bytes, str | None], Awaitable[None]]


class YDocRegistry:
    def __init__(self) -> None:
        self._rooms: dict[UUID, YDocRoom] = {}
        self._subscribers: dict[UUID, set[LocalSubscriber]] = {}
        self._redis_tasks: dict[UUID, asyncio.Task[Any]] = {}
        self._instance_id = uuid.uuid4().hex
        self._lock = asyncio.Lock()

    async def get_or_load(self, board_id: UUID, db: AsyncSession) -> YDocRoom:
        async with self._lock:
            room = self._rooms.get(board_id)
            if room is None:
                room = YDocRoom(board_id)
                await room.hydrate(db)
                self._rooms[board_id] = room
                self._subscribers[board_id] = set()
                self._redis_tasks[board_id] = asyncio.create_task(
                    self._subscribe_redis(board_id)
                )
            return room

    def subscribe(self, board_id: UUID, callback: LocalSubscriber) -> None:
        self._subscribers.setdefault(board_id, set()).add(callback)

    def unsubscribe(self, board_id: UUID, callback: LocalSubscriber) -> None:
        subs = self._subscribers.get(board_id)
        if subs:
            subs.discard(callback)

    async def broadcast_local(
        self,
        board_id: UUID,
        kind: FrameKind,
        data: bytes,
        *,
        exclude_session_id: str | None = None,
    ) -> None:
        for cb in list(self._subscribers.get(board_id, set())):
            try:
                await cb(kind, data, exclude_session_id)
            except Exception:  # noqa: BLE001
                logger.warning("ydoc.local_broadcast_failed", board_id=str(board_id))

    async def publish_remote(self, board_id: UUID, kind: FrameKind, data: bytes) -> None:
        redis = get_redis()
        channel = (
            f"board:{board_id}:updates" if kind == "bin" else f"board:{board_id}:presence"
        )
        # префикс с instance_id, чтобы не зациклиться на собственных сообщениях
        await redis.publish(channel, self._instance_id.encode("ascii") + b"|" + data)

    async def _subscribe_redis(self, board_id: UUID) -> None:
        redis = get_redis()
        channels = {
            f"board:{board_id}:updates": "bin",
            f"board:{board_id}:presence": "text",
        }
        pubsub = redis.pubsub()
        await pubsub.subscribe(*channels.keys())
        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                channel = (
                    message["channel"].decode("utf-8")
                    if isinstance(message["channel"], bytes)
                    else message["channel"]
                )
                kind = channels.get(channel)
                if kind is None:
                    continue
                data: bytes = message["data"]
                sep = data.find(b"|")
                if sep < 0:
                    continue
                origin_instance = data[:sep].decode("ascii", errors="ignore")
                if origin_instance == self._instance_id:
                    continue
                payload = data[sep + 1 :]
                await self.broadcast_local(board_id, kind, payload)  # type: ignore[arg-type]
        finally:
            await pubsub.unsubscribe(*channels.keys())
            await pubsub.aclose()

    async def shutdown_room(self, board_id: UUID) -> None:
        async with self._lock:
            task = self._redis_tasks.pop(board_id, None)
            if task is not None:
                task.cancel()
            self._rooms.pop(board_id, None)
            self._subscribers.pop(board_id, None)


_registry: YDocRegistry | None = None


def get_registry() -> YDocRegistry:
    global _registry
    if _registry is None:
        _registry = YDocRegistry()
    return _registry