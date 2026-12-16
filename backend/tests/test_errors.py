from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import add_error_handling

# A small app used only in these tests.
sample_app = FastAPI()
add_error_handling(sample_app)


@sample_app.get("/items/{item_id}")
def read_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}


@sample_app.get("/crash")
def crash() -> None:
    raise RuntimeError("database password is secret123")


client = TestClient(sample_app, raise_server_exceptions=False)


def test_successful_response_has_request_id() -> None:
    response = client.get("/items/5")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_unknown_address_uses_standard_format() -> None:
    response = client.get("/missing")

    assert response.status_code == 404
    data = response.json()
    assert data["code"] == "not_found"
    assert data["request_id"] == response.headers["X-Request-ID"]


def test_invalid_input_names_the_field_but_hides_the_value() -> None:
    response = client.get("/items/private-value")

    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "invalid_input"
    assert data["details"][0]["field"] == "path.item_id"
    assert "private-value" not in response.text


def test_crash_does_not_leak_the_cause() -> None:
    response = client.get("/crash")

    assert response.status_code == 500
    data = response.json()
    assert data["code"] == "server_error"
    assert data["request_id"] == response.headers["X-Request-ID"]
    assert "secret123" not in response.text