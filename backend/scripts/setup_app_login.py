"""Give the backend its own limited database login and save it in .env.

Running this again creates a new password.
"""

import secrets
import time

import psycopg
from psycopg import sql
from sqlalchemy import make_url, text
from sqlalchemy.exc import OperationalError

from app.core.config import ENV_FILE
from app.core.database import build_engine
from scripts.admin_database import APP_ROLE, get_admin_engine, get_admin_url


def set_password(password: str) -> None:
    connection = get_admin_engine().raw_connection()
    try:
        driver: psycopg.Connection = connection.driver_connection
        # Hashed here, so the real password is never written to a server log.
        password_hash = driver.pgconn.encrypt_password(
            password.encode(), APP_ROLE.encode(), b"scram-sha-256"
        ).decode()
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("alter role {} with login password {}").format(
                    sql.Identifier(APP_ROLE), sql.Literal(password_hash)
                )
            )
        connection.commit()
    finally:
        connection.close()


def build_app_url(admin_url: str, password: str) -> str:
    url = make_url(admin_url)
    # Supabase's pooler expects "role.project", such as "postgres.abc123".
    _, dot, project = (url.username or "").partition(".")
    return url.set(
        username=f"{APP_ROLE}{dot}{project}", password=password
    ).render_as_string(hide_password=False)


def wait_until_ready(app_url: str) -> None:
    """The pooler can take a few seconds to accept a new password."""
    engine = build_engine(app_url, pool_size=1)
    for attempt in range(10):
        try:
            with engine.connect() as connection:
                connection.execute(text("select 1"))
            return
        except OperationalError:
            if attempt == 9:
                raise
            time.sleep(3)


def save_to_env(values: dict[str, str]) -> None:
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    kept = [line for line in lines if line.split("=")[0].strip() not in values]
    new = [f"{name}={value}" for name, value in values.items()]
    ENV_FILE.write_text("\n".join([*kept, *new]) + "\n", encoding="utf-8")


def main() -> None:
    admin_url = get_admin_url()
    password = secrets.token_urlsafe(32)
    app_url = build_app_url(admin_url, password)

    set_password(password)
    print("Login created. Testing it...")
    wait_until_ready(app_url)
    save_to_env({"MIGRATION_DATABASE_URL": admin_url, "DATABASE_URL": app_url})
    print("Done. backend/.env now uses the limited login.")


if __name__ == "__main__":
    main()
