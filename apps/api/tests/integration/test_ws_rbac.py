"""WebSocket: VIEWER не может слать CRDT-апдейты, аноним не может подключиться."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.realtime.protocol import encode_update
from tests.conftest import auth_headers, register_user

pytestmark = pytest.mark.integration


def _ws_url(board_id: str, token: str) -> str:
    return f"/ws/boards/{board_id}?token={token}"


async def test_anon_ws_rejected(client: AsyncClient) -> None:
    # создадим доску, чтобы ID валидный
    owner = await register_user(client, "wsa@example.com")
    r = await client.post(
        "/api/v1/boards", json={"title": "T"}, headers=await auth_headers(owner)
    )
    board_id = r.json()["id"]

    app = create_app()
    with TestClient(app) as tc, pytest.raises(WebSocketDisconnect):
        with tc.websocket_connect(f"/ws/boards/{board_id}?token=") as ws:
            ws.receive_text()  # должны мгновенно закрыть


async def test_viewer_ws_blocked_on_update(client: AsyncClient) -> None:
    owner = await register_user(client, "wso@example.com")
    viewer = await register_user(client, "wsv@example.com")
    board = (
        await client.post(
            "/api/v1/boards", json={"title": "X"}, headers=await auth_headers(owner)
        )
    ).json()
    # пригласить viewer
    inv = await client.post(
        f"/api/v1/boards/{board['id']}/invites",
        json={"role": "VIEWER", "ttl_hours": 1},
        headers=await auth_headers(owner),
    )
    await client.post(
        "/api/v1/boards/invites/accept",
        json={"token": inv.json()["token"]},
        headers=await auth_headers(viewer),
    )

    app = create_app()
    token = viewer["tokens"]["access_token"]
    with TestClient(app) as tc:
        with tc.websocket_connect(_ws_url(board["id"], token)) as ws:
            # сначала получим welcome (text) и SyncStep1 (bytes) — порядок гарантирован
            welcome = ws.receive_text()
            assert '"type":"welcome"' in welcome
            ws.receive_bytes()  # SyncStep1
            # пытаемся отправить апдейт — должны получить close
            with pytest.raises(WebSocketDisconnect):
                ws.send_bytes(encode_update(b"\x00\x00"))
                # вычитываем close
                while True:
                    ws.receive()