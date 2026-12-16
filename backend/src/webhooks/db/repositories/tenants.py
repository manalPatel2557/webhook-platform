"""Tenants (FR-AUTH-01). A global table: no RLS; column grants limit each role (C.5.4)."""

from datetime import datetime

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
                    "SELECT id, name, status, response_capture, created_at, encrypt_payloads"
                    " FROM tenants WHERE id = :id"
                ),
                {"id": tenant_id},
            )
        ).first()
        return (
            Tenant(
                row.id,
                row.name,
                row.status,
                row.response_capture,
                row.created_at,
                row.encrypt_payloads,
            )
            if row
            else None
        )

    async def update_settings(
        self,
        tenant_id: str,
        *,
        name: str | None,
        response_capture: bool | None,
        encrypt_payloads: bool | None = None,
    ) -> None:
        # COALESCE keeps a field unchanged when it was not sent
        await self._conn.execute(
            text(
                "UPDATE tenants SET name = COALESCE(:name, name),"
                " response_capture = COALESCE(:capture, response_capture),"
                " encrypt_payloads = COALESCE(:encrypt, encrypt_payloads) WHERE id = :id"
            ),
            {
                "id": tenant_id,
                "name": name,
                "capture": response_capture,
                "encrypt": encrypt_payloads,
            },
        )

    async def request_deletion(self, tenant_id: str) -> datetime | None:
        requested: datetime | None = await self._conn.scalar(
            text(
                "UPDATE tenants SET status = 'deleting', deletion_requested_at = now()"
                " WHERE id = :id AND status = 'active' RETURNING deletion_requested_at"
            ),
            {"id": tenant_id},
        )
        return requested
