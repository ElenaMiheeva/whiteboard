"""Главный набор тестов на RBAC и безопасность из раздела 4 промта.

Сценарии:
- VIEWER не может изменять фигуры (через WS — отдельный тест)
- EDITOR не может удалять доску
- аноним не может ничего
- IDOR: пользователь A не может открыть/удалить доску пользователя B
- попытка повышения собственной роли владельца
- передача инвайта на другой email
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers, register_user

pytestmark = pytest.mark.integration


async def _create_board(client: AsyncClient, payload: dict, title: str = "B") -> dict:
    r = await client.post(
        "/api/v1/boards", json={"title": title}, headers=await auth_headers(payload)
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _invite_and_accept(
    client: AsyncClient, owner_payload: dict, board_id: str, invitee_payload: dict, role: str
) -> None:
    r = await client.post(
        f"/api/v1/boards/{board_id}/invites",
        json={"role": role, "ttl_hours": 24},
        headers=await auth_headers(owner_payload),
    )
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    r2 = await client.post(
        "/api/v1/boards/invites/accept",
        json={"token": token},
        headers=await auth_headers(invitee_payload),
    )
    assert r2.status_code == 201, r2.text


async def test_anon_cannot_list_boards(client: AsyncClient) -> None:
    r = await client.get("/api/v1/boards")
    assert r.status_code == 401


async def test_anon_cannot_create_board(client: AsyncClient) -> None:
    r = await client.post("/api/v1/boards", json={"title": "x"})
    assert r.status_code == 401


async def test_idor_other_users_board_returns_404(client: AsyncClient) -> None:
    a = await register_user(client, "a@example.com")
    b = await register_user(client, "b@example.com")
    board = await _create_board(client, a)
    r = await client.get(
        f"/api/v1/boards/{board['id']}", headers=await auth_headers(b)
    )
    # 404, чтобы не выдавать факт существования (см. R-3)
    assert r.status_code == 404


async def test_editor_cannot_delete_board(client: AsyncClient) -> None:
    owner = await register_user(client, "owner@example.com")
    editor = await register_user(client, "editor@example.com")
    board = await _create_board(client, owner)
    await _invite_and_accept(client, owner, board["id"], editor, "EDITOR")

    r = await client.delete(
        f"/api/v1/boards/{board['id']}", headers=await auth_headers(editor)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BOARD_ACCESS_DENIED"


async def test_viewer_cannot_rename_board(client: AsyncClient) -> None:
    owner = await register_user(client, "o2@example.com")
    viewer = await register_user(client, "v2@example.com")
    board = await _create_board(client, owner)
    await _invite_and_accept(client, owner, board["id"], viewer, "VIEWER")

    r = await client.patch(
        f"/api/v1/boards/{board['id']}",
        json={"title": "hacked"},
        headers=await auth_headers(viewer),
    )
    assert r.status_code == 403


async def test_owner_cannot_demote_self(client: AsyncClient) -> None:
    owner = await register_user(client, "o3@example.com")
    board = await _create_board(client, owner)
    r = await client.patch(
        f"/api/v1/boards/{board['id']}/members/{owner['user']['id']}",
        json={"role": "EDITOR"},
        headers=await auth_headers(owner),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MEMBER_CANNOT_DEMOTE_SELF"


async def test_invite_for_specific_email_rejects_others(client: AsyncClient) -> None:
    owner = await register_user(client, "o4@example.com")
    intended = await register_user(client, "intended@example.com")
    other = await register_user(client, "other@example.com")
    board = await _create_board(client, owner)

    r = await client.post(
        f"/api/v1/boards/{board['id']}/invites",
        json={"role": "EDITOR", "email": "intended@example.com", "ttl_hours": 1},
        headers=await auth_headers(owner),
    )
    assert r.status_code == 201
    token = r.json()["token"]

    bad = await client.post(
        "/api/v1/boards/invites/accept",
        json={"token": token},
        headers=await auth_headers(other),
    )
    assert bad.status_code == 403
    assert bad.json()["error"]["code"] == "BOARD_ACCESS_DENIED"

    good = await client.post(
        "/api/v1/boards/invites/accept",
        json={"token": token},
        headers=await auth_headers(intended),
    )
    assert good.status_code == 201


async def test_member_cannot_change_roles(client: AsyncClient) -> None:
    """EDITOR/VIEWER не могут менять роли."""
    owner = await register_user(client, "o5@example.com")
    editor = await register_user(client, "e5@example.com")
    third = await register_user(client, "t5@example.com")
    board = await _create_board(client, owner)
    await _invite_and_accept(client, owner, board["id"], editor, "EDITOR")
    await _invite_and_accept(client, owner, board["id"], third, "VIEWER")

    r = await client.patch(
        f"/api/v1/boards/{board['id']}/members/{third['user']['id']}",
        json={"role": "EDITOR"},
        headers=await auth_headers(editor),
    )
    assert r.status_code == 403


async def test_invalid_role_value_422(client: AsyncClient) -> None:
    owner = await register_user(client, "o6@example.com")
    board = await _create_board(client, owner)
    r = await client.post(
        f"/api/v1/boards/{board['id']}/invites",
        json={"role": "SUPERADMIN", "ttl_hours": 1},
        headers=await auth_headers(owner),
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_FAILED"