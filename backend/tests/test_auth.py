import time
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core import auth
from app.main import app

ISSUER = "https://test-project.supabase.co/auth/v1"
USER_ID = str(uuid4())
real_key = ec.generate_private_key(ec.SECP256R1())
other_key = ec.generate_private_key(ec.SECP256R1())

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_test_key(monkeypatch: pytest.MonkeyPatch) -> None:
    key = SimpleNamespace(key=real_key.public_key())
    fake = SimpleNamespace(get_signing_key_from_jwt=lambda token: key)
    monkeypatch.setattr(auth, "get_key_client", lambda: fake)


def make_token(key: Any = real_key, algorithm: str = "ES256", **changes: Any) -> str:
    claims = {
        "sub": USER_ID,
        "email": "asha@example.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "exp": int(time.time()) + 3600,
        **changes,
    }
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm=algorithm)


def get_me(token: str) -> Any:
    return client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})


def test_valid_token_gives_the_user() -> None:
    user = auth.read_token(make_token())

    assert str(user.id) == USER_ID
    assert user.email == "asha@example.com"


def test_missing_token_is_rejected() -> None:
    response = client.get("/api/v1/me")

    assert response.status_code == 401
    assert response.json()["code"] == "not_signed_in"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("not-a-token", id="not a token"),
        pytest.param(make_token(exp=int(time.time()) - 60), id="expired"),
        pytest.param(make_token(exp=None), id="never expires"),
        pytest.param(make_token(key=other_key), id="signed by someone else"),
        pytest.param(make_token(aud="other-app"), id="for another app"),
        pytest.param(make_token(iss="https://evil.example"), id="from elsewhere"),
        pytest.param(make_token(sub="not-a-user-id"), id="bad user ID"),
        pytest.param(make_token(key=None, algorithm="none"), id="not signed"),
        pytest.param(make_token(key="x" * 32, algorithm="HS256"), id="wrong method"),
    ],
)
def test_bad_token_is_rejected(token: str) -> None:
    assert get_me(token).status_code == 401


def test_unreachable_sign_in_service_is_not_a_401(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(token: str) -> None:
        raise jwt.PyJWKClientConnectionError("offline")

    fake = SimpleNamespace(get_signing_key_from_jwt=fail)
    monkeypatch.setattr(auth, "get_key_client", lambda: fake)

    assert get_me(make_token()).status_code == 503


@pytest.mark.parametrize("name", ["", " a ", "x" * 101, "bad\x00name"])
def test_bad_organization_name_is_rejected(name: str) -> None:
    response = client.post(
        "/api/v1/organizations",
        json={"name": name},
        headers={"Authorization": f"Bearer {make_token()}"},
    )

    assert response.status_code == 422


def test_database_failure_returns_503() -> None:
    # The tests use a fake database address, so this request cannot connect.
    response = get_me(make_token())

    assert response.status_code == 503
    assert "127.0.0.1" not in response.text
