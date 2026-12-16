from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.core.config import get_settings

APP_VERSION = "0.1.0"

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=APP_VERSION,
)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


@app.get("/api/v1/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Tell the caller that the backend is running."""
    return HealthResponse(
        status="ok",
        service="marketmind-api",
        version=APP_VERSION,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
    )