"""The worker's claim loop (design C.7.5, C.7.8; FR-DEL-05, FR-DEL-14, NFR-REL-04).

Each pass asks which tenants have due work, claims for each in turn, and hands every lease to
its own task, which sends while a renewer extends the lease every 20 seconds. The loop never
waits for sends: it claims again while it is below its in-flight cap. A tenant whose claim came
back empty while none of its sends are in flight is skipped for a quarter second; one with sends
in flight is only at its endpoint caps, so it is claimed again as soon as a send finishes. On
stop it claims nothing more and gives the sends in flight a grace period; a send still running
after it is cancelled, and its lease simply expires, so another worker takes the job over
(DB-06).

Fairness (FR-DEL-06): while n tenants have due work, each may hold at most ceil(max / n) of this
worker's send slots (its fair share), so one tenant's backlog cannot fill the worker while
another tenant's jobs are ready. A tenant below its share is claimed for the difference only;
a share left unused is free for the others again at the next pass, where n is recounted.
A tenant alone with due work still leaves a tenth of the slots free: if all its endpoints hang,
the next tenant's job starts at once, not when one of those sends times out (NFR-REL-03).
shortcut: the slots are kept, not bytes; a lone tenant's large bodies can still reach `max_bytes`.

With the Kafka queue, `wake` starts a pass at once for tenants whose pointers arrived (NFR-SCAL-02).
Only this loop claims, so the share and the bounds hold on both queues.

Bounds (FR-DEL-10): sends in flight are bounded by count (`max_in_flight`) and by the total
size of their bodies (`max_bytes`). The worker claims nothing while it is at either bound.
shortcut: one claim may overshoot the byte bound by up to its own size (at most 10 bodies of
256 KiB), since sizes are known only after the claim; claim by size if that ever matters.
"""

import asyncio
import logging
import time
from collections import Counter
from collections.abc import Iterable
from functools import partial

from webhooks.core.logging import bind
from webhooks.domain.delivery import Lease
from webhooks.services.delivery import DeliveryService

log = logging.getLogger(__name__)

RENEW_EVERY = 20.0  # seconds; the lease is 60 s (FR-DEL-05)
GRACE = 25.0  # seconds to finish sends after SIGTERM; requests time out after 15 s (NFR-REL-04)
SKIP = 0.25  # seconds a tenant with nothing due and nothing in flight is skipped (C.7.8, CR-08)
PER_ENDPOINT = 10  # the default endpoint limit (DB-13)
MAX_BYTES = 16 * 1024 * 1024  # body bytes in flight per worker (FR-DEL-10)


async def send(service: DeliveryService, lease: Lease, renew_every: float = RENEW_EVERY) -> None:
    """Delivers one lease in a task of its own, renewing it meanwhile. Never raises."""
    bind(tenant_id=lease.tenant_id, message_id=lease.message_id)  # this task's lines only
    renewer = asyncio.create_task(_renew(service, lease, renew_every))
    try:
        await service.deliver(lease)
    except Exception:  # never the URL or headers: they may hold secrets (FR-OPS-07)
        log.exception("Delivery failed", extra={"job_id": lease.job_id})
    finally:
        renewer.cancel()


async def _renew(service: DeliveryService, lease: Lease, every: float) -> None:
    while True:
        await asyncio.sleep(every)
        try:
            if not await service.renew(lease):
                return  # lost: RECORD is fenced, so the late result will be discarded
        except Exception:
            log.exception("Lease renewal failed", extra={"job_id": lease.job_id})


class Dispatcher:
    def __init__(
        self,
        service: DeliveryService,
        *,
        max_in_flight: int = 100,
        max_bytes: int = MAX_BYTES,
        idle: float = SKIP,
        renew_every: float = RENEW_EVERY,
        grace: float = GRACE,
    ) -> None:
        self._service = service
        self._max = max_in_flight
        self._max_bytes = max_bytes
        self._bytes = 0  # body bytes in flight
        self._idle = idle
        self._renew_every = renew_every
        self._grace = grace
        self._tasks: set[asyncio.Task[None]] = set()
        self._skip: dict[str, float] = {}
        self._busy: Counter[str] = Counter()  # sends in flight per tenant
        self._wake = asyncio.Event()

    def wake(self, tenants: Iterable[str]) -> None:
        """New work for these tenants: look for it now, not at the next poll (NFR-SCAL-02)."""
        for tenant in tenants:
            self._skip.pop(tenant, None)
        self._wake.set()

    async def run(self, stop: asyncio.Event) -> None:
        stopping = asyncio.create_task(stop.wait())
        waking = asyncio.create_task(self._wake.wait())
        while not stop.is_set():
            if waking.done():  # before the pass, so a wake during it starts another
                self._wake.clear()
                waking = asyncio.create_task(self._wake.wait())
            try:
                claimed = await self._pass(stop)
            except Exception:  # the database may be restarting: keep the worker alive
                log.exception("Claim pass failed")
                claimed = False
            if not claimed:  # until stop, a wake, a finished send (its endpoint has room) or idle
                await asyncio.wait(
                    {stopping, waking, *self._tasks},
                    timeout=self._idle,
                    return_when=asyncio.FIRST_COMPLETED,
                )
        stopping.cancel()
        waking.cancel()
        await self._drain()

    async def _pass(self, stop: asyncio.Event) -> bool:
        now = time.monotonic()
        tenants = [t for t in await self._service.due_tenants(1000) if self._skip.get(t, 0) <= now]
        # ceil: the fair share (FR-DEL-06); never the last tenth (NFR-REL-03)
        share = min(-(-self._max // max(len(tenants), 1)), self._max - self._max // 10)
        claimed = False
        for tenant in tenants:  # one claim per tenant per pass, in due order (FR-DEL-06)
            if stop.is_set():
                break
            while len(self._tasks) >= self._max or self._bytes >= self._max_bytes:
                await asyncio.wait(self._tasks, return_when=asyncio.FIRST_COMPLETED)
            free = min(self._max - len(self._tasks), share - self._busy[tenant])
            if free <= 0:
                continue  # at its fair share: claimed again when one of its sends finishes
            per_endpoint = min(PER_ENDPOINT, free)
            busy = self._busy[tenant]  # read first: its last send may finish during the claim
            leases = await self._service.claim(tenant, free // per_endpoint, per_endpoint)
            if not leases and not busy:  # capped tenants are not skipped
                self._skip[tenant] = time.monotonic() + SKIP
            for lease in leases:
                task = asyncio.create_task(send(self._service, lease, self._renew_every))
                self._tasks.add(task)
                self._busy[tenant] += 1
                self._bytes += lease.size
                task.add_done_callback(partial(self._finished, tenant, lease.size))
            claimed = claimed or bool(leases)
        return claimed

    def _finished(self, tenant: str, size: int, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        self._bytes -= size
        self._busy[tenant] -= 1
        if not self._busy[tenant]:
            del self._busy[tenant]

    async def _drain(self) -> None:
        if not self._tasks:
            return
        _, late = await asyncio.wait(self._tasks, timeout=self._grace)
        for task in late:
            task.cancel()
        await asyncio.gather(*late, return_exceptions=True)
