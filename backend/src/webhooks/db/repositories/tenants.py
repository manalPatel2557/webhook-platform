"""Tenants (FR-AUTH-01). A global table: no RLS; column grants limit each role (C.5.4)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


class SqlTenantRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, tenant_id: str, name: str) -> None:
        await self._conn.execute(
            text("INSERT INTO tenants (id, name) VALUES (:id, :name)"),
            {"id": tenant_id, "name": name},
        )
