from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check_says_ok() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "marketmind-api"


def test_health_check_time_is_utc() -> None:
    data = client.get("/api/v1/health").json()

    timestamp = datetime.fromisoformat(data["timestamp"])
    assert timestamp.utcoffset() == timedelta(0)


def test_unknown_address_returns_404() -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404