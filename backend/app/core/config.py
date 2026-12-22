from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, SecretStr, StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


def check_database_url(value: SecretStr) -> SecretStr:
    url = value.get_secret_value()
    if not url.startswith("postgresql://"):
        raise ValueError("The database address must start with postgresql://")
    if "[" in url or "]" in url:
        raise ValueError(
            "Replace the password placeholder in the database address with "
            "the real password, and remove the square brackets"
        )
    return value


DatabaseUrl = Annotated[SecretStr, AfterValidator(check_database_url)]


SupabaseUrl = Annotated[
    str, StringConstraints(pattern=r"^https://[a-z0-9-]+\.supabase\.co$")
]


class Settings(BaseSettings):
    """Backend settings, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        # Keeps passwords out of error messages.
        hide_input_in_errors=True,
    )

    app_name: str = "MarketMind AI API"
    environment: Literal["development", "test", "production"]
    database_url: DatabaseUrl
    supabase_url: SupabaseUrl

    @property
    def auth_url(self) -> str:
        return f"{self.supabase_url}/auth/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
