"""Outbox relay service for NFR-SCAL-02 Kafka queue mode.

Reads unpublished rows from `job_outbox` in short per-tenant transactions, publishes to Kafka
with NO transaction open (FR-DEL-14), and deletes the published rows. One worker relays at a time:
a crash between publish and delete sends a pointer twice, which only wakes a worker twice.
"""

import logging

from webhooks.domain.ports import KafkaQueueBroker, UnitOfWork

log = logging.getLogger(__name__)
BATCH = 200


class OutboxRelay:
    def __init__(self, uow: UnitOfWork, broker: KafkaQueueBroker) -> None:
        self._uow = uow
        self._broker = broker

    async def run_once(self) -> int:
        async with self._uow.advisory_lock("webhooks:outbox") as acquired:
            return await self._relay() if acquired else 0

    async def _relay(self) -> int:
        async with self._uow.begin() as repos:
            tenants = await repos.outbox.pending_tenants(100)
        published = 0
        for tenant_id in tenants:
            try:
                async with self._uow.begin(tenant_id=tenant_id) as repos:
                    entries = await repos.outbox.claim_batch(BATCH)
                if not entries:
                    continue
                await self._broker.publish(entries)
                async with self._uow.begin(tenant_id=tenant_id) as repos:
                    await repos.outbox.mark_published([e.seq for e in entries])
                published += len(entries)
            except Exception:
                log.exception("Outbox relay failed", extra={"tenant_id": tenant_id})
        return published
