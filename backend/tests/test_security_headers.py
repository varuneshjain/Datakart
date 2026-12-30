"""Safety headers on every answer, and API pages switched off in production."""

import importlib

import pytest
from fastapi.testclient import TestClient

import app.main
from app.core.config import get_settings
from app.core.security import HEADERS

client = TestClient(app.main.app)


@pytest.mark.parametrize("path", ["/api/v1/health", "/api/v1/does-not-exist", "/api/v1/me"])
def test_every_answer_has_the_safety_headers(path: str) -> None:
    # A normal answer, a 404 and a 401 (not signed in) all carry them.
    response = client.get(path)
    for name, value in HEADERS.items():
        assert response.headers[name] == value


def test_errors_keep_their_request_id() -> None:
    assert client.get("/api/v1/does-not-exist").headers["X-Request-ID"]


def test_api_pages_are_shown_while_building() -> None:
    assert client.get("/openapi.json").status_code == 200


def test_api_pages_are_switched_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        production = importlib.reload(app.main)
        answers = TestClient(production.app)
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert answers.get(path).status_code == 404
        assert answers.get("/api/v1/health").json()["environment"] == "production"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        importlib.reload(app.main)
