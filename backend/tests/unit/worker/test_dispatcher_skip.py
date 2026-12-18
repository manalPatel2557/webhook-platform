"""CR-08 (C.7.8): only a tenant with nothing in flight is skipped after an empty claim."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from webhooks.worker import dispatcher


class _Service:
    """One endpoint at its cap: the first send ends while the second claim is still running."""

    def __init__(self) -> None:
        self.claims = 0
        self.delivered = 0
        self.second_claim = asyncio.Event()
        self.done = asyncio.Event()

    async def due_tenants(self, limit: int) -> list[str]:
        return ["ten"] if self.claims < 3 else []

    async def claim(self, tenant: str, endpoints: int, per_endpoint: int) -> list[Any]:
        self.claims += 1
        if self.claims == 2:
            self.second_claim.set()
            while self.delivered < 1:
                await asyncio.sleep(0)
            for _ in range(5):  # the finished send's callback has run
                await asyncio.sleep(0)
            return []
        return [SimpleNamespace(tenant_id="ten", message_id="msg", job_id="job", size=1)]

    async def deliver(self, lease: Any) -> None:
        if self.delivered == 0:
            await self.second_claim.wait()
        self.delivered += 1
        if self.delivered == 2:
            self.done.set()


async def test_a_send_that_ends_during_the_claim_does_not_pause_its_tenant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "SKIP", 30.0)
    service, stop = _Service(), asyncio.Event()
    worker: Any = dispatcher.Dispatcher(service, idle=0.01)  # type: ignore[arg-type]
    running = asyncio.create_task(worker.run(stop))
    try:
        await asyncio.wait_for(service.done.wait(), 2)
    finally:
        stop.set()
        await running
