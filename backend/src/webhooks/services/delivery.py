"""The worker's four short transactions around one delivery (design C.5.6, section 6).

CLAIM, ATTEMPT START, RENEW and RECORD each run in their own transaction, and none is open
while the HTTP request runs (FR-DEL-14). Every write after the claim is fenced by the lease's
token, so a worker that lost its lease changes nothing: those calls return False or None.
"""

import logging
import random
from collections.abc import Callable

from webhooks.core.errors import TransientDatabaseError
from webhooks.domain.audit import AuditEvent
from webhooks.domain.delivery import (
    DEFER_DELAY,
    ENDPOINT_DISABLED,
    AttemptMissingError,
    Lease,
    Outcome,
    Started,
    decide,
)
from webhooks.domain.ports import UnitOfWork
from webhooks.domain.retry_classes import RetryClassTable

log = logging.getLogger(__name__)

RECORD_TRIES = 4  # the first try and up to 3 retries (C.5.6)
GONE = "gone"  # disabled_reason after a 410 (FR-DEL-11)


class DeliveryService:
    def __init__(
        self,
        uow: UnitOfWork,
        worker_id: str,
        table: RetryClassTable,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._uow = uow
        self._worker = worker_id
        self._table = table
        self._jitter = jitter

    async def due_tenants(self, limit: int) -> list[str]:
        async with self._uow.begin() as repos:  # a lookup function: no tenant context needed
            return await repos.jobs.due_tenants(limit)

    async def claim(
        self, tenant_id: str, max_endpoints: int = 10, per_endpoint_cap: int = 10
    ) -> list[Lease]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.jobs.claim(tenant_id, self._worker, max_endpoints, per_endpoint_cap)

    async def start(self, lease: Lease) -> Started | None:
        """None: the lease was lost or its attempts are used up; send nothing."""
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.start_attempt(lease, self._worker)

    async def renew(self, lease: Lease) -> bool:
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.renew(lease)

    async def defer(self, lease: Lease) -> bool:
        """The key provider is down before the attempt (T4): the attempt is not used up."""
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.defer(lease, DEFER_DELAY)

    async def record(self, lease: Lease, started: Started, outcome: Outcome) -> bool:
        """True if this result is the job's; False if a newer claim owns it, or RECORD broke
        an invariant and the job waits for takeover."""
        for attempt in range(RECORD_TRIES):
            try:
                return await self._record(lease, started, outcome, retried=attempt > 0)
            except TransientDatabaseError:
                if attempt == RECORD_TRIES - 1:
                    raise
                log.info("RECORD rolled back; retrying", extra={"job_id": lease.job_id})
            except AttemptMissingError:
                log.error("RECORD found no open attempt", extra={"job_id": lease.job_id})
                return False
        raise AssertionError("unreachable")  # pragma: no cover

    async def _record(
        self, lease: Lease, started: Started, outcome: Outcome, *, retried: bool
    ) -> bool:
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            enabled, now = await repos.endpoints.lock_for_record(lease.endpoint_id)
            decision = decide(
                outcome,
                attempt_count=started.attempt_number,
                short_failures=lease.short_failures,
                endpoint_enabled=enabled,
                table=self._table,
                now=now,
                jitter=self._jitter,
            )
            error_class = outcome.error.value if outcome.error else None
            if not await repos.jobs.finish_job(lease, decision, error_class):
                # an earlier try may have committed: then our attempt row is already closed
                return retried and await repos.jobs.attempt_finished(lease, started)
            if await repos.jobs.finish_attempt(lease, started, outcome) != 1:
                raise AttemptMissingError("No open attempt for this lease.")  # rolls back
            if outcome.error is None:
                await repos.endpoints.record_success(lease.endpoint_id, started.started_at)
            elif decision.gate_pause is not None:
                await repos.endpoints.close_gate(lease.endpoint_id, decision.gate_pause)
            elif decision.gone:
                await repos.endpoints.disable(lease.endpoint_id, GONE)
                await repos.jobs.cancel_waiting([lease.endpoint_id], ENDPOINT_DISABLED)
                await repos.audit.append(
                    AuditEvent(
                        lease.tenant_id,
                        "system",
                        None,
                        "endpoint.disabled_by_410",
                        "endpoint",
                        lease.endpoint_id,
                    )
                )
        return True
