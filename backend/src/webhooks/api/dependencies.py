"""Authentication for routes (design C.8.2).

Order of checks: authenticate, resolve the tenant, check the role, and only then let the
service open its transaction with that tenant (FR-AUTH-05).
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from webhooks.api.pagination import Cursors
from webhooks.core.errors import BadRequestError, ForbiddenError, UnauthenticatedError
from webhooks.domain.accounts import Principal, TenantMember
from webhooks.domain.api_keys import KEY_PREFIX, allows
from webhooks.services.auth import AuthService
from webhooks.services.portal import PortalService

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
    request: Request,
) -> TenantMember:
    """A session user acting in the tenant named by X-Tenant-Id, as a member of it."""
    member = await auth.member(user_id, x_tenant_id)
    request.state.tenant_id = member.tenant_id  # for the request's log line (NFR-OBS-02)
    return member


def request_id(request: Request) -> str | None:
    value: str | None = getattr(request.state, "request_id", None)
    return value


def cursors(request: Request) -> Cursors:
    value: Cursors = request.app.state.cursors
    return value


def portal_service(request: Request) -> PortalService:
    service: PortalService = request.app.state.portal
    return service


async def _portal_principal(request: Request, portal: PortalService, cookie: str) -> Principal:
    """FR-POR-02, 03: the session's one application, and a CSRF token on every write."""
    session = await portal.session(cookie)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        portal.check_csrf(session, request.headers.get("x-csrf-token"))
    request.state.portal = True  # the middleware adds Referrer-Policy: no-referrer
    return portal.principal(session, cookie, request.path_params.get("app"))


def authorize(scope: str) -> Callable[..., Awaitable[Principal]]:
    """A route dependency: an API key with `scope`, a member's session with X-Tenant-Id, or a
    portal session cookie for the application in the path (FR-POR-02)."""

    async def principal(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
        auth: Annotated[AuthService, Depends(auth_service)],
        portal: Annotated[PortalService, Depends(portal_service)],
        request: Request,
        x_tenant_id: Annotated[
            str | None, Header(description="With a user session: the tenant to act in")
        ] = None,
        wh_portal: Annotated[str | None, Cookie(include_in_schema=False)] = None,
    ) -> Principal:
        if credentials is None and wh_portal is not None:
            found = await _portal_principal(request, portal, wh_portal)
            request.state.tenant_id = found.tenant_id
            if not allows(found.scopes, scope):
                raise ForbiddenError(f"The portal cannot use {scope}.")
            return found
        token = bearer_token(credentials)
        if token.startswith(KEY_PREFIX):
            found = await auth.authenticate_key(token)  # the key fixes the tenant
        elif x_tenant_id is None:
            await auth.authenticate(token)  # 401 first if the session is bad
            raise BadRequestError("Send X-Tenant-Id: ten_... with a user session.")
        else:
            found = auth.principal_of(
                await auth.member(await auth.authenticate(token), x_tenant_id)
            )
        request.state.tenant_id = found.tenant_id  # for the request's log line (NFR-OBS-02)
        if not allows(found.scopes, scope):
            raise ForbiddenError(f"This needs the {scope} scope.")
        return found

    return principal
