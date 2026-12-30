"""Member management answers: database refusals become clear HTTP answers."""

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError

from app.api.v1.members import AddInput, refused


class Diag:
    def __init__(self, message):
        self.message_primary = message


class Orig(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.sqlstate = code
        self.diag = Diag(message)


def error(code: str, message: str = "From the database") -> DBAPIError:
    return DBAPIError("select 1", {}, Orig(code, message))


@pytest.mark.parametrize("code, status", [("42501", 403), ("P0002", 404), ("23514", 400), ("23505", 409),
                                          ("22023", 400)])
def test_refusals_become_clear_answers(code: str, status: int) -> None:
    answer = refused(error(code, "A business needs at least one owner."))
    assert answer.status_code == status
    if code == "23505":
        assert answer.detail == "That person is already a member of this business."
    else:
        assert answer.detail == "A business needs at least one owner."


def test_unexpected_database_errors_are_not_hidden() -> None:
    with pytest.raises(DBAPIError):
        refused(error("40001"))


def test_email_and_role_are_checked() -> None:
    assert AddInput(email="  priya@shop.in ", role="viewer").email == "priya@shop.in"
    for bad in ({"email": "not-an-email", "role": "viewer"}, {"email": "a@b.co", "role": "boss"}):
        with pytest.raises(ValidationError):
            AddInput(**bad)
