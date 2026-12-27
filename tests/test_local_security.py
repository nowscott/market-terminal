from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.security import (
    ALLOWED_HOSTS_ENV,
    API_TOKEN_ENV,
    API_TOKEN_HEADER,
    install_local_security,
    validate_api_token,
)


TOKEN = "test-only-local-api-token-0123456789abcdef"


def _secure_client(monkeypatch, *, token: str | None = TOKEN):
    if token is None:
        monkeypatch.delenv(API_TOKEN_ENV, raising=False)
    else:
        monkeypatch.setenv(API_TOKEN_ENV, token)
    monkeypatch.delenv(ALLOWED_HOSTS_ENV, raising=False)
    monkeypatch.delenv("MARKET_TERMINAL_HOST", raising=False)

    test_app = FastAPI()
    install_local_security(test_app)

    @test_app.get("/api/ping")
    async def api_ping() -> dict[str, bool]:
        return {"ok": True}

    @test_app.get("/public")
    async def public() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(test_app, base_url="http://127.0.0.1:8765")


@pytest.fixture
def secure_client(monkeypatch):
    with _secure_client(monkeypatch) as client:
        yield client


def test_api_requires_per_launch_token(secure_client) -> None:
    assert secure_client.get("/api/ping").status_code == 401
    assert secure_client.get("/api/ping", headers={API_TOKEN_HEADER: "wrong-token"}).status_code == 401
    assert secure_client.get("/api/ping", params={"token": TOKEN}).status_code == 401
    allowed = secure_client.get("/api/ping", headers={API_TOKEN_HEADER: TOKEN})
    assert allowed.status_code == 200 and allowed.json() == {"ok": True}
    assert secure_client.get("/public").status_code == 200


def test_untrusted_host_is_rejected(secure_client) -> None:
    blocked = secure_client.get(
        "/api/ping", headers={"host": "attacker.example", API_TOKEN_HEADER: TOKEN}
    )
    assert blocked.status_code == 400
    assert secure_client.get("/public", headers={"host": "attacker.example"}).status_code == 400


def test_cross_origin_is_rejected_but_same_origin_is_allowed(secure_client) -> None:
    auth = {API_TOKEN_HEADER: TOKEN}
    hostile = secure_client.get("/api/ping", headers={**auth, "origin": "http://attacker.example"})
    assert hostile.status_code == 403
    wrong_port = secure_client.get(
        "/api/ping", headers={**auth, "origin": "http://127.0.0.1:9999"}
    )
    assert wrong_port.status_code == 403
    same = secure_client.get(
        "/api/ping", headers={**auth, "origin": "http://127.0.0.1:8765"}
    )
    assert same.status_code == 200


def test_api_fails_closed_when_token_is_not_configured(monkeypatch) -> None:
    with _secure_client(monkeypatch, token=None) as client:
        response = client.get("/api/ping", headers={API_TOKEN_HEADER: TOKEN})
        assert response.status_code == 503


def test_token_validation_rejects_short_values() -> None:
    with pytest.raises(ValueError):
        validate_api_token("short")
    assert validate_api_token(" " + TOKEN + " ") == TOKEN
