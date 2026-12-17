from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from uuid import UUID

from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.core.config import get_settings


def build_engine(database_url: str, pool_size: int = 5) -> Engine:
    return create_engine(
        make_url(database_url).set(drivername="postgresql+psycopg"),
        pool_size=pool_size,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"sslmode": "require", "connect_timeout": 10},
    )


@lru_cache
def get_engine() -> Engine:
    """Create the database connection pool once and reuse it."""
    return build_engine(get_settings().database_url.get_secret_value())


@contextmanager
def user_session(user_id: UUID) -> Iterator[Session]:
    """Open a transaction that can see only what this user may see.

    The user ID lasts for this transaction only, so the next request
    that reuses the same connection cannot inherit it.
    """
    with Session(get_engine()) as session, session.begin():
        session.execute(
            text("select set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )
        yield session


def check_connection() -> str:
    """Connect to the database and return its PostgreSQL version."""
    with get_engine().connect() as connection:
        return str(connection.execute(text("show server_version")).scalar_one())
