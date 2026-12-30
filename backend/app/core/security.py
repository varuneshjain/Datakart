"""Browser safety headers on every API answer.

The frontend reaches the API through its own address (a Next.js rewrite), so the API needs no
CORS rules: a page on another site cannot read its answers. These headers add:

    X-Content-Type-Options: nosniff  a browser never treats an answer as another file type
    X-Frame-Options: DENY            the API cannot be shown inside another site's page
    Referrer-Policy: no-referrer     links do not reveal API addresses
    Cache-Control: no-store          business data is never kept by shared caches or proxies
"""

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import RequestResponseEndpoint

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def add_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        return response
