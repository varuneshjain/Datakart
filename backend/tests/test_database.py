import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app import main
from app.core.config import Settings

client = TestClient(main.app)


def test_database_health_says_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "check_connection", lambda: "17.0")

    response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_failure_hides_the_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> str:
        raise OperationalError("select 1", None, Exception("private-host"))

    monkeypatch.setattr(main, "check_connection", fail)

    response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
    assert "private-host" not in response.text


def test_bad_database_url_does_not_leak_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:[hunter2]@host/db")

    with pytest.raises(ValidationError) as error:
        Settings()

    assert "hunter2" not in str(error.value)