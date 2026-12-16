"""The customer portal (FR-POR-01 to 03, FR-END-06): the reserved V1.1 routes of C.8.6.

Tenants create links and end sessions with `portal:write`. The customer opens the link,
`/portal/redeem` swaps the token for an HttpOnly, Secure, SameSite=Strict session cookie and
redirects to the portal page without the token. The CSRF token is handed over in a readable
SameSite=Strict cookie; the portal page echoes it in X-CSRF-Token on every write.
Portal requests then use the ordinary `/v1/apps/{app}/...` routes 19-32 with that cookie:
`authorize()` checks the application, the scopes and the CSRF token (CR-12).
"""

import os
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse

from webhooks.api.dependencies import authorize, portal_service, request_id
from webhooks.api.schemas.v11 import NoticeList, NoticeOut, PortalLinkOut, PortalSessionOut
from webhooks.core.errors import UnauthenticatedError
from webhooks.domain.accounts import Principal
from webhooks.domain.portal import COOKIE, LINK_LIFETIME, SESSION_LIFETIME, PortalSession
from webhooks.services.portal import PortalService

router = APIRouter(tags=["portal"])

Service = Annotated[PortalService, Depends(portal_service)]
Manager = Annotated[Principal, Depends(authorize("portal:write"))]
RequestId = Annotated[str | None, Depends(request_id)]
CSRF_COOKIE = "wh_portal_csrf"


async def _session(
    service: Service, wh_portal: Annotated[str | None, Cookie()] = None
) -> PortalSession:
    if wh_portal is None:
        raise UnauthenticatedError("No portal session.")
    return await service.session(wh_portal)


Session = Annotated[PortalSession, Depends(_session)]


@router.post("/v1/apps/{app}/portal-links", status_code=201)
async def create_portal_link(
    app: str, who: Manager, service: Service, rid: RequestId
) -> PortalLinkOut:
    """A single-use, 10-minute link: a bearer capability for the intended customer only."""
    app_id, token = await service.create_link(who, app, rid)
    base = os.environ.get("WEBHOOK_PUBLIC_URL", "").rstrip("/")
    return PortalLinkOut(
        url=f"{base}/portal/redeem?token={token}",
        token=token,
        application_id=app_id,
        expires_in=int(LINK_LIFETIME.total_seconds()),
    )


@router.delete("/v1/apps/{app}/portal-sessions", status_code=204)
async def revoke_portal_sessions(app: str, who: Manager, service: Service, rid: RequestId) -> None:
    await service.revoke(who, app, rid)


@router.get("/portal/redeem", include_in_schema=False)
async def redeem(service: Service, token: Annotated[str, Query(max_length=100)]) -> Response:
    app_id, session, csrf = await service.redeem(token)
    target = os.environ.get("WEBHOOK_PORTAL_PATH", "/portal/") + f"?app={app_id}"
    response = RedirectResponse(target, status_code=303)  # the URL no longer holds the token
    age = int(SESSION_LIFETIME.total_seconds())
    response.set_cookie(
        COOKIE, session, max_age=age, httponly=True, secure=True, samesite="strict", path="/"
    )
    response.set_cookie(
        CSRF_COOKIE, csrf, max_age=age, httponly=False, secure=True, samesite="strict", path="/"
    )
    return response


@router.get("/v1/portal/session")
async def portal_session(session: Session, request: Request) -> PortalSessionOut:
    request.state.portal = True
    return PortalSessionOut(application_id=session.application_id, external_id=session.external_id)


@router.get("/v1/portal/notices")
async def portal_notices(session: Session, service: Service, request: Request) -> NoticeList:
    """The same failure notices owners and admins are emailed (FR-END-06)."""
    request.state.portal = True
    return NoticeList(
        data=[
            NoticeOut(
                endpoint_id=n.endpoint_id,
                disabled=n.disabled,
                dead_jobs=n.dead_jobs,
                first_at=n.first_at,
                last_at=n.last_at,
                sent_at=n.sent_at,
            )
            for n in await service.notices(session)
        ]
    )
