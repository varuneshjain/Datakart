"""The owner login. Only scripts use it, never the running backend."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, make_url

from app.core.config import ENV_FILE, DatabaseUrl
from app.core.database import build_engine

APP_ROLE = "app_api"


class AdminSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    migration_database_url: DatabaseUrl | None = None
    database_url: DatabaseUrl | None = None


def get_admin_url() -> str:
    settings = AdminSettings()
    # Before setup_app_login has run, the owner login is in DATABASE_URL.
    value = settings.migration_database_url or settings.database_url
    if value is None:
        raise SystemExit("Add MIGRATION_DATABASE_URL to backend/.env first.")

    url = value.get_secret_value()
    if (make_url(url).username or "").split(".")[0] == APP_ROLE:
        raise SystemExit("MIGRATION_DATABASE_URL must use the postgres login.")
    return url


def get_admin_engine() -> Engine:
    return build_engine(get_admin_url(), pool_size=1)
