"""Memberships (FR-AUTH-01, DB-10). Listing needs the user context: policy own_memberships."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.accounts import Membership


class SqlMembershipRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, tenant_id: str, user_id: str, role: str) -> None:
        await self._conn.execute(
            text("INSERT INTO memberships (tenant_id, user_id, role) VALUES (:t, :u, :r)"),
            {"t": tenant_id, "u": user_id, "r": role},
        )

    async def list_for_user(self, user_id: str) -> list[Membership]:
        result = await self._conn.execute(
            text(
                "SELECT m.tenant_id, t.name, m.role FROM memberships m"
                " JOIN tenants t ON t.id = m.tenant_id"
                " WHERE m.user_id = :u AND t.status = 'active' ORDER BY m.created_at, m.tenant_id"
            ),
            {"u": user_id},
        )
        return [Membership(row.tenant_id, row.name, row.role) for row in result]
