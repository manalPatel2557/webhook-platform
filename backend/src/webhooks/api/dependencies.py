"""Authentication for routes (design C.8.2).

Order of checks: authenticate, resolve the tenant, check the role, and only then let the
service open its transaction with that tenant (FR-AUTH-05). API key authentication arrives
with the first route that accepts a key (M3 block 4).
"""

from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from webhooks.core.errors import ForbiddenError, UnauthenticatedError
from webhooks.domain.accounts import TenantMember
from webhooks.domain.api_keys import KEY_PREFIX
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
    if token.startswith(KEY_PREFIX):  # keys never manage keys, members or settings (C.8.2)
        raise ForbiddenError("This route needs a user session, not an API key.")
    return await auth.authenticate(token)


async def tenant_member(
    user_id: Annotated[str, Depends(session_user)],
    x_tenant_id: Annotated[str, Header(description="The tenant to act in: ten_...")],
    auth: Annotated[AuthService, Depends(auth_service)],
) -> TenantMember:
    """A session user acting in the tenant named by X-Tenant-Id, as a member of it."""
    return await auth.member(user_id, x_tenant_id)


def request_id(request: Request) -> str | None:
    value: str | None = getattr(request.state, "request_id", None)
    return value
