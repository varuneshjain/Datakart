from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
FORM = {"organization_id": "00000000-0000-0000-0000-000000000001", "template": "orders"}


def test_upload_needs_sign_in() -> None:
    response = client.post("/api/v1/imports", data=FORM, files={"file": ("o.csv", b"x")})

    assert response.status_code == 401


def test_history_needs_sign_in() -> None:
    response = client.get("/api/v1/imports", params={"organization_id": FORM["organization_id"]})

    assert response.status_code == 401
