import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import (accounts, analytics, exports, imports, marketplaces, members, recommendations,
                        stock_settings)
from app.core.config import get_settings
from app.core.database import check_connection
from app.core.errors import add_error_handling
from app.core.security import add_security_headers

APP_VERSION = "0.1.0"

logger = logging.getLogger("uvicorn.error")
settings = get_settings()

# The interactive API pages (/docs) help while building. In production they are switched off,
# so the list of endpoints is not published.
show_docs = settings.environment != "production"
app = FastAPI(
    title=settings.app_name,
    version=APP_VERSION,
    docs_url="/docs" if show_docs else None,
    redoc_url="/redoc" if show_docs else None,
    openapi_url="/openapi.json" if show_docs else None,
)
add_error_handling(app)
add_security_headers(app)
app.include_router(accounts.router)
app.include_router(imports.router)
app.include_router(analytics.router)
app.include_router(recommendations.router)
app.include_router(marketplaces.router)
app.include_router(exports.router)
app.include_router(members.router)
app.include_router(stock_settings.router)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/api/v1/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Tell the caller that the backend is running."""
    return HealthResponse(
        status="ok",
        service="datakart-api",
        version=APP_VERSION,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
    )


@app.get(
    "/api/v1/health/database",
    response_model=DatabaseHealthResponse,
    tags=["System"],
)
def database_health_check() -> DatabaseHealthResponse:
    """Tell the caller that the backend can reach the database."""
    try:
        check_connection()
    except SQLAlchemyError as error:
        logger.error("Database check failed: %s", error)
        raise HTTPException(
            status_code=503,
            detail="The database is not available right now.",
        ) from error
    return DatabaseHealthResponse(status="ok")
