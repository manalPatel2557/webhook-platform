"""The worker's claim loop (design C.7.5, C.7.8; FR-DEL-05, FR-DEL-14, NFR-REL-04).

Each pass asks which tenants have due work, claims for each in turn, and hands every lease to
its own task, which sends while a renewer extends the lease every 20 seconds. The loop never
waits for sends: it claims again while it is below its in-flight cap. A tenant whose claim came
back empty is skipped for a second. On stop it claims nothing more and gives the sends in
flight a grace period; a send still running after it is cancelled, and its lease simply
expires, so another worker takes the job over (DB-06).
"""

import asyncio
import contextlib
import logging
import time

from webhooks.core.logging import bind
from webhooks.domain.delivery import Lease
from webhooks.services.delivery import DeliveryService

log = logging.getLogger(__name__)

RENEW_EVERY = 20.0  # seconds; the lease is 60 s (FR-DEL-05)
GRACE = 25.0  # seconds to finish sends after SIGTERM; requests time out after 15 s (NFR-REL-04)
SKIP = 1.0  # seconds a tenant with nothing claimable is skipped (C.7.8)
PER_ENDPOINT = 10  # the default endpoint limit (DB-13)


class Dispatcher:
    def __init__(
        self,
        service: DeliveryService,
        *,
        max_in_flight: int = 100,
        idle: float = 1.0,
        renew_every: float = RENEW_EVERY,
        grace: float = GRACE,
    ) -> None:
        self._service = service
        self._max = max_in_flight
        self._idle = idle
        self._renew_every = renew_every
        self._grace = grace
        self._tasks: set[asyncio.Task[None]] = set()
        self._skip: dict[str, float] = {}

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                claimed = await self._pass(stop)
            except Exception:  # the database may be restarting: keep the worker alive
                log.exception("Claim pass failed")
                claimed = False
            if not claimed:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), self._idle)
        await self._drain()

    async def _pass(self, stop: asyncio.Event) -> bool:
        now = time.monotonic()
        tenants = [t for t in await self._service.due_tenants(1000) if self._skip.get(t, 0) <= now]
        claimed = False
        for tenant in tenants:  # one claim per tenant per pass, in due order (FR-DEL-06)
            if stop.is_set():
                break
            while len(self._tasks) >= self._max:
                await asyncio.wait(self._tasks, return_when=asyncio.FIRST_COMPLETED)
            free = self._max - len(self._tasks)
            per_endpoint = min(PER_ENDPOINT, free)
            leases = await self._service.claim(tenant, free // per_endpoint, per_endpoint)
            if not leases:
                self._skip[tenant] = time.monotonic() + SKIP
            for lease in leases:
                task = asyncio.create_task(self._send(lease))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)
            claimed = claimed or bool(leases)
        return claimed

    async def _send(self, lease: Lease) -> None:
        bind(tenant_id=lease.tenant_id, message_id=lease.message_id)  # this task's lines only
        renewer = asyncio.create_task(self._renew(lease))
        try:
            await self._service.deliver(lease)
        except Exception:  # never the URL or headers: they may hold secrets (FR-OPS-07)
            log.exception("Delivery failed", extra={"job_id": lease.job_id})
        finally:
            renewer.cancel()

    async def _renew(self, lease: Lease) -> None:
        while True:
            await asyncio.sleep(self._renew_every)
            try:
                if not await self._service.renew(lease):
                    return  # lost: RECORD is fenced, so the late result will be discarded
            except Exception:
                log.exception("Lease renewal failed", extra={"job_id": lease.job_id})

    async def _drain(self) -> None:
        if not self._tasks:
            return
        _, late = await asyncio.wait(self._tasks, timeout=self._grace)
        for task in late:
            task.cancel()
        await asyncio.gather(*late, return_exceptions=True)
