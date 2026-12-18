"""Transactional outbox repository for NFR-SCAL-02 Kafka queueing."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.messages import OutboxEntry


class SqlOutboxRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def pending_tenants(self, limit: int) -> list[str]:
        result = await self._conn.execute(
            text("SELECT tenant_id FROM lookup.pending_outbox_tenants(:limit)"), {"limit": limit}
        )
        return list(result.scalars())

    async def claim_batch(self, limit: int) -> list[OutboxEntry]:
        rows = (
            await self._conn.execute(
                text(
                    "SELECT seq, tenant_id, job_id, endpoint_id, ordering_key"
                    " FROM job_outbox WHERE published_at IS NULL"
                    " ORDER BY seq LIMIT :limit"
                ),
                {"limit": limit},
            )
        ).all()
        return [
            OutboxEntry(r.seq, r.tenant_id, r.job_id, r.endpoint_id, r.ordering_key) for r in rows
        ]

    async def mark_published(self, seqs: list[int]) -> None:
        """Published rows have no further use, and kept ones slow every later job deletion."""
        if not seqs:
            return
        await self._conn.execute(
            text(
                "DELETE FROM job_outbox WHERE tenant_id = current_setting('app.tenant_id')"
                " AND seq = ANY(CAST(:seqs AS bigint[]))"
            ),
            {"seqs": seqs},
        )
