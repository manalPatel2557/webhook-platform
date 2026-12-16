"""Audit events, hash-chained per tenant (FR-KEY-03, FR-OPS-01, C.5.4).

The app roles may only insert events. Each append locks the tenant's row in
`audit_chain_heads`, so appends of one tenant are serialised and every event links to the one
before it. It runs last in its transaction, after any endpoint and job locks (DB-15).
"""

import builtins
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.audit import GENESIS, AuditEvent, StoredAuditEvent, chain_hash


class SqlAuditLog:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def append(self, event: AuditEvent) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO audit_chain_heads (tenant_id, last_hash) VALUES (:tenant, :genesis)"
                " ON CONFLICT (tenant_id) DO NOTHING"
            ),
            {"tenant": event.tenant_id, "genesis": GENESIS},
        )
        head = (
            await self._conn.execute(
                text(
                    "SELECT last_hash, now() AS now FROM audit_chain_heads"
                    " WHERE tenant_id = :tenant FOR UPDATE"
                ),
                {"tenant": event.tenant_id},
            )
        ).one()
        prev, occurred_at = bytes(head.last_hash), head.now
        link = chain_hash(prev, event, occurred_at)
        await self._conn.execute(
            text(
                "INSERT INTO audit_events (tenant_id, occurred_at, actor_type, actor_id, action,"
                " target_type, target_id, request_id, prev_hash, hash) VALUES (:tenant, :at,"
                " :actor_type, :actor_id, :action, :target_type, :target_id, :request_id,"
                " :prev, :hash)"
            ),
            {
                "tenant": event.tenant_id,
                "at": occurred_at,
                "actor_type": event.actor_type,
                "actor_id": event.actor_id,
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "request_id": event.request_id,
                "prev": prev,
                "hash": link,
            },
        )
        await self._conn.execute(
            text(
                "UPDATE audit_chain_heads SET last_hash = :hash, updated_at = now()"
                " WHERE tenant_id = :tenant"
            ),
            {"tenant": event.tenant_id, "hash": link},
        )

    async def chain(
        self, tenant_id: str, after: int, limit: int
    ) -> builtins.list[StoredAuditEvent]:
        """Oldest first, for the verifier (FR-OPS-02). Filters by tenant explicitly: the owner
        role that runs it may bypass RLS."""
        result = await self._conn.execute(
            text(
                "SELECT id, occurred_at, tenant_id, actor_type, actor_id, action, target_type,"
                " target_id, request_id, prev_hash, hash FROM audit_events"
                " WHERE tenant_id = :tenant AND id > :after ORDER BY id LIMIT :limit"
            ),
            {"tenant": tenant_id, "after": after, "limit": limit},
        )
        return [_stored(row) for row in result]

    async def head(self, tenant_id: str) -> bytes | None:
        value = await self._conn.scalar(
            text("SELECT last_hash FROM audit_chain_heads WHERE tenant_id = :tenant"),
            {"tenant": tenant_id},
        )
        return bytes(value) if value is not None else None

    async def list(self, limit: int, before: int | None) -> builtins.list[StoredAuditEvent]:
        """Newest first; `before` is the last ID of the previous page (GET /v1/audit-events)."""
        result = await self._conn.execute(
            text(
                "SELECT id, occurred_at, tenant_id, actor_type, actor_id, action, target_type,"
                " target_id, request_id, prev_hash, hash FROM audit_events"
                " WHERE (CAST(:before AS bigint) IS NULL OR id < :before)"
                " ORDER BY id DESC LIMIT :limit"
            ),
            {"before": before, "limit": limit},
        )
        return [_stored(row) for row in result]


def _stored(row: Row[Any]) -> StoredAuditEvent:
    return StoredAuditEvent(
        row.id,
        row.occurred_at,
        AuditEvent(
            row.tenant_id,
            row.actor_type,
            row.actor_id,
            row.action,
            row.target_type,
            row.target_id,
            row.request_id,
        ),
        bytes(row.hash) if row.hash is not None else None,
        bytes(row.prev_hash) if row.prev_hash is not None else None,
    )
