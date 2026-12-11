"""Audit events (FR-KEY-03). The app roles may only insert (C.5.4); V1.1 adds the hash chain."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.audit import AuditEvent


class SqlAuditLog:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def append(self, event: AuditEvent) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO audit_events (tenant_id, actor_type, actor_id, action, target_type,"
                " target_id, request_id) VALUES (:tenant, :actor_type, :actor_id, :action,"
                " :target_type, :target_id, :request_id)"
            ),
            {
                "tenant": event.tenant_id,
                "actor_type": event.actor_type,
                "actor_id": event.actor_id,
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "request_id": event.request_id,
            },
        )
