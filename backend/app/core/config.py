from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Backend settings, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Keeps passwords out of error messages.
        hide_input_in_errors=True,
    )

    app_name: str = "MarketMind AI API"
    environment: Literal["development", "test", "production"]
    database_url: SecretStr

    @field_validator("database_url")
    @classmethod
    def check_database_url(cls, value: SecretStr) -> SecretStr:
        url = value.get_secret_value()
        if not url.startswith("postgresql://"):
            raise ValueError("DATABASE_URL must start with postgresql://")
        if "[" in url or "]" in url:
            raise ValueError(
                "Replace [YOUR-PASSWORD] in DATABASE_URL with the real "
                "password, and remove the square brackets"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()