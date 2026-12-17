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
                    "SELECT id, name, status, response_capture, created_at, encrypt_payloads,"
                    " plan, monthly_message_limit, application_limit, endpoint_limit"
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
                row.plan,
                row.monthly_message_limit,
                row.application_limit,
                row.endpoint_limit,
            )
            if row
            else None
        )

    async def lock_for_limit(self, tenant_id: str) -> Tenant | None:
        """Serialise limit checks per tenant via transaction-scoped advisory lock (FR-BIL-02)."""
        await self._conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"plan:{tenant_id}"},
        )
        return await self.get(tenant_id)

    async def set_plan(
        self,
        tenant_id: str,
        *,
        plan: str,
        monthly_message_limit: int | None,
        application_limit: int | None,
        endpoint_limit: int | None,
    ) -> bool:
        result = await self._conn.execute(
            text(
                "UPDATE tenants SET plan = :plan,"
                " monthly_message_limit = :msg_limit,"
                " application_limit = :app_limit,"
                " endpoint_limit = :ep_limit"
                " WHERE id = :id AND status <> 'deleted'"
            ),
            {
                "id": tenant_id,
                "plan": plan,
                "msg_limit": monthly_message_limit,
                "app_limit": application_limit,
                "ep_limit": endpoint_limit,
            },
        )
        return result.rowcount == 1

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
