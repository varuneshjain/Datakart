import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_environment_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "test")

    assert Settings().environment == "test"


def test_wrong_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "wrong-value")

    with pytest.raises(ValidationError):
        Settings()