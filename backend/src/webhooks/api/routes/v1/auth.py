"""Routes 1-4 (design C.8.6): register, log in, log out, me."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from webhooks.api.dependencies import auth_service, bearer_token, session_user
from webhooks.api.schemas.auth import (
    LoginRequest,
    LoginResponse,
    MembershipOut,
    MeResponse,
    RegisterRequest,
    RegisterResponse,
    TenantOut,
    UserOut,
)
from webhooks.domain.accounts import Membership
from webhooks.services.auth import AuthService

router = APIRouter(prefix="/v1/auth", tags=["auth"])

Auth = Annotated[AuthService, Depends(auth_service)]


def _memberships(memberships: list[Membership]) -> list[MembershipOut]:
    return [
        MembershipOut(tenant_id=m.tenant_id, tenant_name=m.tenant_name, role=m.role)
        for m in memberships
    ]


@router.post("/register", status_code=201)
async def register(body: RegisterRequest, response: Response, auth: Auth) -> RegisterResponse:
    done = await auth.register(body.email, body.password, body.tenant_name)
    response.headers["Location"] = "/v1/auth/me"
    return RegisterResponse(
        user=UserOut(id=done.user.id, email=done.user.email),
        tenant=TenantOut(id=done.tenant_id, name=done.tenant_name),
        session_token=done.session.token,
        expires_at=done.session.expires_at,
    )


@router.post("/login")
async def login(body: LoginRequest, auth: Auth) -> LoginResponse:
    session, memberships = await auth.login(body.email, body.password)
    return LoginResponse(
        session_token=session.token,
        expires_at=session.expires_at,
        memberships=_memberships(memberships),
    )


@router.post("/logout", status_code=204, dependencies=[Depends(session_user)])
async def logout(token: Annotated[str, Depends(bearer_token)], auth: Auth) -> None:
    await auth.logout(token)


@router.get("/me")
async def me(user_id: Annotated[str, Depends(session_user)], auth: Auth) -> MeResponse:
    user, memberships = await auth.me(user_id)
    return MeResponse(
        user=UserOut(id=user.id, email=user.email), memberships=_memberships(memberships)
    )
