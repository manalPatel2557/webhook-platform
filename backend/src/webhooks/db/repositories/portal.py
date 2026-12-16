"""Portal links and sessions (FR-POR-01 to 03): hashes only, never the tokens."""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.portal import PortalSession


class SqlPortalRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add_link(
        self, link_id: str, application_id: str, token_hash: bytes, expires_at: datetime
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO portal_links (tenant_id, id, application_id, token_hash, expires_at)"
                " VALUES (current_setting('app.tenant_id'), :id, :app, :hash, :expires)"
            ),
            {"id": link_id, "app": application_id, "hash": token_hash, "expires": expires_at},
        )

    async def redeem(self, token_hash: bytes) -> tuple[str, str] | None:
        """(tenant, application) if the link was valid; it is used up either way after this."""
        row = (
            await self._conn.execute(
                text("SELECT tenant_id, application_id FROM lookup.redeem_portal_link(:h)"),
                {"h": token_hash},
            )
        ).first()
        return (row.tenant_id, row.application_id) if row else None

    async def add_session(
        self,
        session_id: str,
        application_id: str,
        token_hash: bytes,
        csrf_hash: bytes,
        expires_at: datetime,
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO portal_sessions (tenant_id, id, application_id, token_hash,"
                " csrf_hash, expires_at) VALUES (current_setting('app.tenant_id'), :id, :app,"
                " :hash, :csrf, :expires)"
            ),
            {
                "id": session_id,
                "app": application_id,
                "hash": token_hash,
                "csrf": csrf_hash,
                "expires": expires_at,
            },
        )

    async def lookup_session(self, token_hash: bytes) -> PortalSession | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT tenant_id, application_id, external_id, csrf_hash"
                    " FROM lookup.lookup_portal_session(:h)"
                ),
                {"h": token_hash},
            )
        ).first()
        if row is None:
            return None
        return PortalSession(
            row.tenant_id, row.application_id, row.external_id, bytes(row.csrf_hash)
        )

    async def revoke_all(self, application_id: str) -> int:
        """End every session and unredeemed link of the application (FR-POR-03)."""
        sessions = await self._conn.execute(
            text(
                "UPDATE portal_sessions SET revoked_at = now()"
                " WHERE application_id = :app AND revoked_at IS NULL"
            ),
            {"app": application_id},
        )
        links = await self._conn.execute(
            text(
                "UPDATE portal_links SET revoked_at = now()"
                " WHERE application_id = :app AND revoked_at IS NULL AND redeemed_at IS NULL"
            ),
            {"app": application_id},
        )
        return sessions.rowcount + links.rowcount
