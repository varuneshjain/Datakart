import logging
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

logger = logging.getLogger("uvicorn.error")

REQUEST_ID_HEADER = "X-Request-ID"

ERROR_CODES = {
    400: "bad_request",
    401: "not_signed_in",
    403: "not_allowed",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    503: "service_unavailable",
}


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []
    request_id: str


def build_error(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    request_id = request.state.request_id
    body = ErrorResponse(
        code=code,
        message=message,
        details=details or [],
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
        headers={REQUEST_ID_HEADER: request_id},
    )


def add_error_handling(app: FastAPI) -> None:
    """Give every request an ID and every error the same format."""

    @app.middleware("http")
    async def add_request_id(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response

    @app.exception_handler(HTTPException)
    async def handle_http_error(
        request: Request, error: HTTPException
    ) -> JSONResponse:
        response = build_error(
            request,
            status_code=error.status_code,
            code=ERROR_CODES.get(error.status_code, "request_failed"),
            message=str(error.detail),
        )
        response.headers.update(error.headers or {})
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_invalid_input(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        # The rejected value is left out because it could be private.
        details = [
            ErrorDetail(
                field=".".join(str(part) for part in item["loc"]),
                message=item["msg"],
            )
            for item in error.errors()
        ]
        return build_error(
            request,
            status_code=422,
            code="invalid_input",
            message="Some of the information sent is not valid.",
            details=details,
        )

    @app.exception_handler(OperationalError)
    async def handle_database_error(
        request: Request, error: OperationalError
    ) -> JSONResponse:
        logger.error(
            "Database error, request_id=%s: %s", request.state.request_id, error
        )
        return build_error(
            request,
            status_code=503,
            code="service_unavailable",
            message="The database is not available right now. Please try again.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, error: Exception
    ) -> JSONResponse:
        # The real cause goes to the server log, never to the user.
        logger.error("Unexpected error, request_id=%s", request.state.request_id, exc_info=error)
        return build_error(
            request,
            status_code=500,
            code="server_error",
            message="Something went wrong on our side. Please try again.",
        )
