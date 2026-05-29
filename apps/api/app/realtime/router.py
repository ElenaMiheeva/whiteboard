"""WebSocket-эндпоинт /ws/boards/{board_id}.

Один эндпоинт обслуживает оба канала:
  - бинарные фреймы — Yjs sync protocol v1 (документ доски)
  - текстовые фреймы — JSON control (presence, awareness, ping)
"""

from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocketState

from app.auth.models import User
from app.auth.security import decode_access_token
from app.config import get_settings
from app.members.service import MembersService
from app.realtime.protocol import (
    decode_sync_message,
    encode_sync_step_1,
    encode_sync_step_2,
)
from app.realtime.registry import FrameKind, get_registry
from app.realtime.schemas import (
    AwarenessSet,
    ClientMessage,
    CursorMoved,
    Ping,
    PresenceCursor,
    PresenceJoin,
    PresenceLeave,
    Welcome,
    WsError,
)
from app.shared.audit import write_audit
from app.shared.db import get_sessionmaker
from app.shared.errors import TokenInvalid
from app.shared.logging import get_logger
from app.shared.types import BoardRole

router = APIRouter()
logger = get_logger(__name__)

_CURSOR_COLORS = [
    "ef4444", "f97316", "eab308", "22c55e", "06b6d4", "3b82f6", "8b5cf6", "ec4899",
]


def _color_for(user_id: UUID) -> str:
    return _CURSOR_COLORS[user_id.int % len(_CURSOR_COLORS)]


async def _send_json(ws: WebSocket, payload: dict[str, Any]) -> None:
    await ws.send_text(json.dumps(payload, separators=(",", ":"), default=str))


async def _close_with_error(ws: WebSocket, code: int, error_code: str, message: str) -> None:
    if ws.application_state != WebSocketState.DISCONNECTED:
        try:
            if ws.application_state == WebSocketState.CONNECTED:
                await _send_json(ws, WsError(code=error_code, message=message).model_dump())
        finally:
            await ws.close(code=code)


async def _authenticate(token: str | None, db: AsyncSession) -> User:
    if not token:
        raise TokenInvalid("Missing token")
    payload = decode_access_token(token)
    user_id = UUID(payload["sub"])
    user = await db.get(User, user_id)
    if user is None:
        raise TokenInvalid("User no longer exists")
    return user


@router.websocket("/ws/boards/{board_id}")
async def board_socket(
    ws: WebSocket,
    board_id: UUID,
    token: str | None = Query(default=None),
) -> None:
    settings = get_settings()
    sessionmaker = get_sessionmaker()
    registry = get_registry()
    session_id = secrets.token_hex(8)

    await ws.accept()

    # 1. auth + RBAC
    try:
        async with sessionmaker() as db:
            user = await _authenticate(token, db)
            role = await MembersService(db).require_role(
                board_id, user.id, at_least=BoardRole.VIEWER
            )
    except Exception as e:  # noqa: BLE001
        logger.warning("ws.auth_failed", reason=type(e).__name__)
        await _close_with_error(
            ws, status.WS_1008_POLICY_VIOLATION, "WS_AUTH_FAILED", "Authentication failed"
        )
        return

    # 2. подгружаем room
    async with sessionmaker() as db:
        room = await registry.get_or_load(board_id, db)

    # 3. локальный subscriber: пушит фреймы из других сокетов в наш
    async def subscriber(kind: FrameKind, data: bytes, exclude_sid: str | None) -> None:
        if exclude_sid == session_id:
            return
        if ws.application_state != WebSocketState.CONNECTED:
            return
        try:
            if kind == "bin":
                await ws.send_bytes(data)
            else:
                await ws.send_text(data.decode("utf-8"))
        except Exception:  # noqa: BLE001
            pass

    registry.subscribe(board_id, subscriber)

    # 4. welcome + полный серверный стейт + запрос дельты от клиента
    await _send_json(
        ws,
        Welcome(
            user_id=user.id,
            role=role,
            peers=[],
            snapshot_version=room.snapshot_version,
        ).model_dump(mode="json"),
    )
    # SyncStep2 = весь стейт сервера (клиент мгновенно увидит все фигуры).
    server_state = await room.state_as_update()
    await ws.send_bytes(encode_sync_step_2(server_state))
    # SyncStep1 = просим клиента ответить тем, чего у нас ещё нет (его offline-edits).
    await ws.send_bytes(encode_sync_step_1(b""))

    # 5. broadcast presence.join остальным
    join_text = json.dumps(
        PresenceJoin(
            user_id=user.id, name=user.display_name, color=_color_for(user.id)
        ).model_dump(mode="json"),
        separators=(",", ":"),
        default=str,
    )
    await registry.broadcast_local(
        board_id, "text", join_text.encode("utf-8"), exclude_session_id=session_id
    )
    await registry.publish_remote(board_id, "text", join_text.encode("utf-8"))

    msg_window: list[float] = []

    try:
        while True:
            try:
                msg = await asyncio.wait_for(
                    ws.receive(), timeout=settings.ws_idle_timeout_sec
                )
            except TimeoutError:
                await ws.close(code=status.WS_1001_GOING_AWAY)
                break

            if msg["type"] == "websocket.disconnect":
                break

            # rate limit per-conn
            now = asyncio.get_event_loop().time()
            msg_window = [t for t in msg_window if now - t < 1.0]
            msg_window.append(now)
            if len(msg_window) > settings.rate_limit_ws_messages_per_sec:
                await _close_with_error(
                    ws, status.WS_1008_POLICY_VIOLATION, "WS_RATE_LIMIT", "Too many messages"
                )
                break

            # --- бинарь = CRDT ---
            if msg.get("bytes") is not None:
                if not role.can_edit:
                    await _close_with_error(
                        ws,
                        status.WS_1008_POLICY_VIOLATION,
                        "WS_FORBIDDEN_WRITE",
                        "Viewer cannot send CRDT updates",
                    )
                    async with sessionmaker() as db:
                        await write_audit(
                            db,
                            action="ws.forbidden_write",
                            user_id=user.id,
                            meta={"board_id": str(board_id)},
                        )
                        await db.commit()
                    break
                frame: bytes = msg["bytes"]
                if len(frame) > settings.ws_max_frame_bytes:
                    await _close_with_error(
                        ws,
                        status.WS_1009_MESSAGE_TOO_BIG,
                        "WS_FRAME_TOO_BIG",
                        "Frame exceeds limit",
                    )
                    break
                try:
                    decode_sync_message(frame)
                except ValueError:
                    continue  # фаззинг: молча отбрасываем мусор

                reply, broadcast = await room.apply_client_frame(frame)
                if reply is not None:
                    # ответ инициатору (например, SyncStep2 в ответ на SyncStep1)
                    await ws.send_bytes(reply)
                if broadcast is not None:
                    # рассылаем другим клиентам (Update от любого источника)
                    await registry.broadcast_local(
                        board_id, "bin", broadcast, exclude_session_id=session_id
                    )
                    await registry.publish_remote(board_id, "bin", broadcast)

                if room.needs_snapshot(settings.ydoc_snapshot_interval_sec):
                    async with sessionmaker() as db:
                        await room.persist(db)
                        await db.commit()
                continue

            # --- текст = control channel ---
            if msg.get("text") is not None:
                try:
                    parsed = ClientMessage.model_validate_json(msg["text"]).root
                except ValidationError:
                    continue
                if isinstance(parsed, CursorMoved):
                    cursor = json.dumps(
                        PresenceCursor(
                            user_id=user.id, x=parsed.x, y=parsed.y
                        ).model_dump(mode="json"),
                        separators=(",", ":"),
                        default=str,
                    ).encode("utf-8")
                    await registry.broadcast_local(
                        board_id, "text", cursor, exclude_session_id=session_id
                    )
                    await registry.publish_remote(board_id, "text", cursor)
                elif isinstance(parsed, AwarenessSet):
                    pass  # awareness — задел на расширение
                elif isinstance(parsed, Ping):
                    pass

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("ws.unhandled", board_id=str(board_id), user_id=str(user.id))
    finally:
        registry.unsubscribe(board_id, subscriber)
        leave = json.dumps(
            PresenceLeave(user_id=user.id).model_dump(mode="json"),
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        try:
            await registry.broadcast_local(
                board_id, "text", leave, exclude_session_id=session_id
            )
            await registry.publish_remote(board_id, "text", leave)
        except Exception:  # noqa: BLE001
            pass