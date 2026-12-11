"""Authentication for routes (design C.8.2). API keys and X-Tenant-Id arrive in M3 block 3."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from webhooks.core.errors import UnauthenticatedError
from webhooks.services.auth import AuthService

_bearer = HTTPBearer(auto_error=False)  # our own 401 shape instead of FastAPI's


def auth_service(request: Request) -> AuthService:
    service: AuthService = request.app.state.auth
    return service


def bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None:
        raise UnauthenticatedError("Send Authorization: Bearer <token>.")
    return credentials.credentials


async def session_user(
    token: Annotated[str, Depends(bearer_token)],
    auth: Annotated[AuthService, Depends(auth_service)],
) -> str:
    """The user ID of a valid session; every session route depends on this."""
    return await auth.authenticate(token)
