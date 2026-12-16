from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create the database connection pool once and reuse it."""
    database_url = get_settings().database_url.get_secret_value()
    return create_engine(
        make_url(database_url).set(drivername="postgresql+psycopg"),
        pool_size=5,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"sslmode": "require", "connect_timeout": 10},
    )


def get_session() -> Iterator[Session]:
    """Give one request its own database session, then close it."""
    with Session(get_engine()) as session:
        yield session


def check_connection() -> str:
    """Connect to the database and return its PostgreSQL version."""
    with get_engine().connect() as connection:
        return str(connection.execute(text("show server_version")).scalar_one())