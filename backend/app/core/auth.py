from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import get_settings

# Supabase signs each login with a private key. The backend checks the
# signature with the matching public keys, so it needs no secret.
ALLOWED_ALGORITHMS = ["ES256", "RS256"]

bearer = HTTPBearer(auto_error=False)


class User(BaseModel):
    id: UUID
    email: str | None = None


@lru_cache
def get_key_client() -> jwt.PyJWKClient:
    url = f"{get_settings().auth_url}/.well-known/jwks.json"
    return jwt.PyJWKClient(url, timeout=5)


def read_token(token: str) -> User:
    """Return the user a login token belongs to, or raise if it is not valid."""
    key = get_key_client().get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        key.key,
        algorithms=ALLOWED_ALGORITHMS,
        audience="authenticated",
        issuer=get_settings().auth_url,
        leeway=10,
        options={"require": ["exp", "sub", "aud", "iss"]},
    )
    return User(id=claims["sub"], email=claims.get("email"))


def not_signed_in() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Please sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise not_signed_in()
    try:
        return read_token(credentials.credentials)
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(
            status_code=503,
            detail="Sign-in cannot be checked right now. Please try again.",
        ) from error
    except (jwt.PyJWTError, ValueError) as error:
        raise not_signed_in() from error


CurrentUser = Annotated[User, Depends(get_current_user)]
