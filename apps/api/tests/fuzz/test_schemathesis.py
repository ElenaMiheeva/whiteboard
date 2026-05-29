"""Schemathesis-фаззинг REST API.

Подключает дополнительный кастомный check `no_idor_oracle`: на эндпоинтах с {id}
случайный UUID должен возвращать 404, а не 403, чтобы не утекало существование чужих ресурсов.
"""

from __future__ import annotations

import pytest
import schemathesis
from schemathesis import Case
from schemathesis.checks import not_a_server_error, response_schema_conformance

from app.main import create_app

pytestmark = [pytest.mark.fuzz, pytest.mark.integration]

# Скармливаем приложение напрямую через ASGI — никаких внешних HTTP.
schema = schemathesis.from_asgi("/openapi.json", create_app())


def no_idor_oracle(response, case: Case) -> None:
    """Для эндпоинтов с path-параметром {id|board_id|user_id|token}: если
    запрос к случайному (несуществующему) ресурсу выдаёт 403 — это IDOR-oracle.
    Должен быть 404 (или 401/422 — но не 403).
    """
    if response.status_code != 403:
        return
    path = case.operation.path
    suspect = any(p in path for p in ["{id}", "{board_id}", "{user_id}", "{token}"])
    if not suspect:
        return
    raise AssertionError(
        f"IDOR oracle: {case.method} {case.operation.path} вернул 403 для случайного id "
        f"(должно быть 404, чтобы не выдавать существование ресурса). "
        f"path_params={case.path_parameters}"
    )


@pytest.fixture(scope="session")
def auth_headers_for_fuzz() -> dict[str, str]:
    """Регистрирует фаззинг-пользователя и возвращает Bearer-заголовок.

    Делается синхронно через TestClient, чтобы Schemathesis-фикстура была проще.
    """
    from starlette.testclient import TestClient

    app = create_app()
    with TestClient(app) as tc:
        r = tc.post(
            "/api/v1/auth/register",
            json={
                "email": "fuzzer@example.com",
                "password": "Password123!fuzz",
                "display_name": "Fuzzer",
            },
        )
        if r.status_code == 409:
            r = tc.post(
                "/api/v1/auth/login",
                json={"email": "fuzzer@example.com", "password": "Password123!fuzz"},
            )
        assert r.status_code in (200, 201), r.text
        token = r.json()["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@schema.parametrize()
@pytest.mark.hypothesis(max_examples=200, deadline=None)
def test_api_does_not_crash_or_drift(case: Case, auth_headers_for_fuzz: dict[str, str]) -> None:
    """Главный фаззинг-сценарий: гоним 200 кейсов на каждый эндпоинт OpenAPI.

    Checks:
        - not_a_server_error: 5xx запрещены
        - response_schema_conformance: ответ должен валидироваться по схеме
        - no_idor_oracle: 403 на случайный {id} запрещён
    """
    case.call_and_validate(
        headers=auth_headers_for_fuzz,
        checks=(not_a_server_error, response_schema_conformance, no_idor_oracle),
    )
