"""The customer portal (FR-POR-01 to 03, FR-END-06).

Links and sessions are random 256-bit tokens kept only as SHA-256 hashes. A link is used up by
its first redemption, valid or not. A session is bound to one application and carries a CSRF
token (returned once at redemption) that state-changing requests must echo.
"""

import hmac
import secrets

from webhooks.core.clock import Clock
from webhooks.core.errors import ForbiddenError, NotFoundError, UnauthenticatedError
from webhooks.core.ids import new_id
from webhooks.domain.accounts import Principal
from webhooks.domain.audit import AuditEvent
from webhooks.domain.notices import Notice
from webhooks.domain.portal import (
    LINK_LIFETIME,
    LINK_PREFIX,
    SCOPES,
    SESSION_LIFETIME,
    SESSION_PREFIX,
    PortalSession,
)
from webhooks.domain.ports import UnitOfWork
from webhooks.services.auth import hash_token


class PortalService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def create_link(
        self, who: Principal, app_ref: str, request_id: str | None
    ) -> tuple[str, str]:
        """(application ID, link token): shown once, for the intended customer only."""
        token = LINK_PREFIX + secrets.token_urlsafe(32)
        link_id = new_id("pl")
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            if app is None:
                raise NotFoundError("Application not found.")
            await repos.portal.add_link(
                link_id, app.id, hash_token(token), self._clock.now() + LINK_LIFETIME
            )
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "portal_link.created",
                    "application",
                    app.id,
                    request_id,
                )
            )
        return app.id, token

    async def revoke(self, who: Principal, app_ref: str, request_id: str | None) -> None:
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            if app is None:
                raise NotFoundError("Application not found.")
            await repos.portal.revoke_all(app.id)
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "portal_sessions.revoked",
                    "application",
                    app.id,
                    request_id,
                )
            )

    async def redeem(self, link_token: str) -> tuple[str, str, str]:
        """(application ID, session token, CSRF token) for a valid, unused link."""
        if not link_token.startswith(LINK_PREFIX):
            raise UnauthenticatedError("Portal link is malformed.")
        async with self._uow.begin() as repos:
            found = await repos.portal.redeem(hash_token(link_token))
        if found is None:
            raise UnauthenticatedError("Portal link is unknown, used, revoked or expired.")
        tenant_id, app_id = found
        session = SESSION_PREFIX + secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        session_id = new_id("ps")
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.portal.add_session(
                session_id,
                app_id,
                hash_token(session),
                hash_token(csrf),
                self._clock.now() + SESSION_LIFETIME,
            )
            await repos.audit.append(
                AuditEvent(
                    tenant_id, "portal", session_id, "portal.redeemed", "application", app_id
                )
            )
        return app_id, session, csrf

    async def session(self, token: str) -> PortalSession:
        if not token.startswith(SESSION_PREFIX):
            raise UnauthenticatedError("Portal session is missing or malformed.")
        async with self._uow.begin() as repos:
            found = await repos.portal.lookup_session(hash_token(token))
        if found is None:
            raise UnauthenticatedError("Portal session is unknown, expired or revoked.")
        return found

    @staticmethod
    def principal(session: PortalSession, token: str, app_ref: str | None) -> Principal:
        """FR-POR-02: every portal request is checked against the session's application."""
        # only routes that name the application in their path; others could reach other apps
        if app_ref is None or app_ref not in (session.application_id, session.external_id):
            raise ForbiddenError("This portal session is for another application.")
        # the actor is the session, named by a hash prefix: never the token (FR-OPS-07)
        actor = "ps:" + hash_token(token).hex()[:16]
        return Principal(session.tenant_id, "portal", actor, SCOPES)

    @staticmethod
    def check_csrf(session: PortalSession, csrf: str | None) -> None:
        if csrf is None or not hmac.compare_digest(hash_token(csrf), session.csrf_hash):
            raise ForbiddenError("Send the portal's X-CSRF-Token with this request.")

    async def notices(self, session: PortalSession) -> list[Notice]:
        async with self._uow.begin(tenant_id=session.tenant_id) as repos:
            return await repos.notices.for_application(session.application_id)
