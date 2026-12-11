"""Tenants (FR-AUTH-01). A global table: no RLS; column grants limit each role (C.5.4)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.accounts import Tenant


class SqlTenantRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, tenant_id: str, name: str) -> None:
        await self._conn.execute(
            text("INSERT INTO tenants (id, name) VALUES (:id, :name)"),
            {"id": tenant_id, "name": name},
        )

    async def get(self, tenant_id: str) -> Tenant | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT id, name, status, response_capture, created_at"
                    " FROM tenants WHERE id = :id"
                ),
                {"id": tenant_id},
            )
        ).first()
        return (
            Tenant(row.id, row.name, row.status, row.response_capture, row.created_at)
            if row
            else None
        )

    async def update_settings(
        self, tenant_id: str, *, name: str | None, response_capture: bool | None
    ) -> None:
        # COALESCE keeps a field unchanged when it was not sent
        await self._conn.execute(
            text(
                "UPDATE tenants SET name = COALESCE(:name, name),"
                " response_capture = COALESCE(:capture, response_capture) WHERE id = :id"
            ),
            {"id": tenant_id, "name": name, "capture": response_capture},
        )
