"""FR-DEL-06: a tenant with a large backlog cannot take the slots of another tenant's ready jobs.

FR-DEL-10: the worker stops claiming while the bodies in flight reach its byte bound.
"""

import asyncio
from typing import Any

from webhooks.domain.delivery import Lease
from webhooks.worker.dispatcher import Dispatcher


class _Service:
    """Every tenant has endless due work; sends hang until released."""

    def __init__(self, tenants: list[str]) -> None:
        self.tenants = tenants
        self.claimed: dict[str, int] = dict.fromkeys(tenants, 0)
        self.release = asyncio.Event()

    async def due_tenants(self, limit: int) -> list[str]:
        return self.tenants

    async def claim(self, tenant: str, max_endpoints: int, per_endpoint: int) -> list[Lease]:
        n = max_endpoints * per_endpoint
        self.claimed[tenant] += n
        return [Lease(tenant, f"job{i}", "msg", "ep", 1, 0, 0, 1000) for i in range(n)]

    async def deliver(self, lease: Lease) -> bool:
        await self.release.wait()
        return True

    async def renew(self, lease: Lease) -> bool:
        return True


async def test_the_first_due_tenant_takes_only_its_share() -> None:
    service = _Service(["ten_big", "ten_small"])
    dispatcher = Dispatcher(service, max_in_flight=20)  # type: ignore[arg-type]
    stop = asyncio.Event()
    run: Any = asyncio.create_task(dispatcher.run(stop))
    await asyncio.sleep(0.05)
    assert service.claimed == {"ten_big": 10, "ten_small": 10}
    stop.set()
    service.release.set()
    await run


async def test_a_lone_tenant_leaves_a_tenth_of_the_slots_for_the_next_one() -> None:
    """NFR-REL-03: all of its sends hang, and another tenant's job still starts at once."""
    service = _Service(["ten_only"])
    service.claimed["ten_next"] = 0
    dispatcher = Dispatcher(service, max_in_flight=20)  # type: ignore[arg-type]
    stop = asyncio.Event()
    run: Any = asyncio.create_task(dispatcher.run(stop))
    await asyncio.sleep(0.05)
    assert service.claimed == {"ten_only": 18, "ten_next": 0}
    service.tenants = ["ten_only", "ten_next"]
    async with asyncio.timeout(2):
        while not service.claimed["ten_next"]:  # nothing has been released
            await asyncio.sleep(0.01)
    assert service.claimed == {"ten_only": 18, "ten_next": 2}
    stop.set()
    service.release.set()
    await run


class _TenAtATime(_Service):
    async def claim(self, tenant: str, max_endpoints: int, per_endpoint: int) -> list[Lease]:
        return (await super().claim(tenant, 1, 10))[:10]


async def test_claims_stop_at_the_byte_bound() -> None:
    service = _TenAtATime(["ten_only"])
    dispatcher = Dispatcher(service, max_in_flight=100, max_bytes=5000)  # type: ignore[arg-type]
    stop = asyncio.Event()
    run: Any = asyncio.create_task(dispatcher.run(stop))
    await asyncio.sleep(0.05)
    assert service.claimed == {"ten_only": 10}  # one claim of 10 x 1000 bytes, then none
    stop.set()
    service.release.set()
    await run
