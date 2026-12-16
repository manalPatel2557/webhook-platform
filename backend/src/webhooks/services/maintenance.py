"""The worker's housekeeping pass (C.5.8, DB-17, C.8.6; DR-06, DR-08, DR-12).

Each pass purges expired sessions, then visits every tenant in its own transactions: a
tenant being deleted loses its rows batch by batch and, when none is left, its name; any
other tenant loses expired idempotency records, messages and jobs past retention, and the
soft-deleted endpoints and applications nothing refers to any more. Every batch commits on
its own, so a pass never holds locks for long, and a crash loses at most one batch of work.

It also disables failing endpoints (FR-END-05): no success for 5 days and a failed attempt in
the last day, recorded with reason `failing`; their waiting jobs are cancelled (FR-END-09)
and the owners are notified (FR-END-06).
The open breaker already probes every minute while jobs wait, more often than once a day.
"""

import logging

from webhooks.domain.endpoints import FAILING
from webhooks.domain.ports import UnitOfWork
from webhooks.services.endpoints import disable_and_cancel

log = logging.getLogger(__name__)

MAX_BATCHES = 20  # per tenant and kind of work in one pass, so one tenant cannot hog it


class MaintenanceService:
    def __init__(self, uow: UnitOfWork, retention_days: int) -> None:
        if not 1 <= retention_days <= 90:
            raise ValueError("retention_days must be 1-90 (DR-08)")
        self._uow = uow
        self._days = retention_days

    async def run_once(self) -> None:
        async with self._uow.begin() as repos:  # a lookup function and the global table
            await repos.maintenance.purge_sessions()
            tenants = await repos.maintenance.tenants()
        for tenant_id, status in tenants:
            try:
                if status == "deleting":
                    await self._delete_tenant(tenant_id)
                else:
                    await self._tidy(tenant_id)
            except Exception:  # one tenant's failure must not stop the others
                log.exception("Maintenance failed", extra={"tenant_id": tenant_id})

    async def _delete_tenant(self, tenant_id: str) -> None:
        for _ in range(MAX_BATCHES):
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                if await repos.maintenance.purge_tenant():
                    continue
                await repos.maintenance.finish_tenant_deletion(tenant_id)
                log.info("Tenant deleted", extra={"tenant_id": tenant_id})
                return

    async def _tidy(self, tenant_id: str) -> None:
        for _ in range(MAX_BATCHES):
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                done = (
                    await repos.maintenance.purge_idempotency()
                    + await repos.maintenance.purge_retention(self._days)
                ) == 0
            if done:
                break
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.maintenance.remove_deleted_resources()
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            failing = await repos.endpoints.disable_failing(FAILING)
            await disable_and_cancel(repos, failing)
            for endpoint_id in failing:
                await repos.notices.fold(endpoint_id, disabled=True)  # FR-END-06
        if failing:
            log.info("Failing endpoints disabled", extra={"tenant_id": tenant_id})
