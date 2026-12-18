"""NFR-SCAL-02, NFR-REL-03 (ADR-0028, amended): Kafka pointers only wake the Dispatcher.

The idle time and the pause of a tenant are 30 s here, so within a test only a wake starts a pass.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from typing import Any

import pytest

from webhooks.worker import dispatcher as dispatcher_module
from webhooks.worker.dispatcher import Dispatcher
from webhooks.worker.main import _consume_kafka

from .test_fairness import _Service as _EndlessWork


class _Service:
    """Counts passes and claims; a claim finds nothing."""

    def __init__(self, due: list[str]) -> None:
        self.due = due
        self.passes = 0
        self.claims = 0
        self.go = asyncio.Event()  # a pass waits for it
        self.go.set()

    async def due_tenants(self, limit: int) -> list[str]:
        self.passes += 1
        await self.go.wait()
        return self.due

    async def claim(self, tenant: str, max_endpoints: int, per_endpoint: int) -> list[Any]:
        self.claims += 1
        return []


@asynccontextmanager
async def _running(dispatcher: Dispatcher) -> AsyncIterator[None]:
    stop = asyncio.Event()
    task = asyncio.create_task(dispatcher.run(stop))
    try:
        yield
    finally:
        stop.set()
        await asyncio.wait_for(task, 2)


async def _until(check: Callable[[], bool]) -> None:
    async with asyncio.timeout(2):
        while not check():
            await asyncio.sleep(0.001)


@pytest.fixture(autouse=True)
def _long_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dispatcher_module, "SKIP", 30.0)


async def test_a_wake_starts_one_pass_at_once() -> None:
    service = _Service([])
    dispatcher = Dispatcher(service, idle=30)  # type: ignore[arg-type]
    async with _running(dispatcher):
        await asyncio.sleep(0.05)
        assert service.passes == 1  # idle
        dispatcher.wake(["ten"])
        await _until(lambda: service.passes == 2)
        await asyncio.sleep(0.05)
        assert service.passes == 2  # the wake was used up
        dispatcher.wake(["ten"])
        await _until(lambda: service.passes == 3)


async def test_a_wake_ends_the_pause_of_its_own_tenants_only() -> None:
    service = _Service(["ten"])
    dispatcher = Dispatcher(service, idle=30)  # type: ignore[arg-type]
    async with _running(dispatcher):
        await _until(lambda: service.claims == 1)  # found nothing, so the tenant is paused
        await asyncio.sleep(0.05)
        dispatcher.wake(["ten_other"])
        await _until(lambda: service.passes == 2)
        await asyncio.sleep(0.05)
        assert service.claims == 1
        dispatcher.wake(["ten"])
        await _until(lambda: service.claims == 2)


async def test_a_wake_during_a_pass_starts_another() -> None:
    service = _Service([])
    service.go.clear()
    dispatcher = Dispatcher(service, idle=30)  # type: ignore[arg-type]
    async with _running(dispatcher):
        await _until(lambda: service.passes == 1)
        dispatcher.wake(["ten"])  # this pass has already read which tenants are due
        service.go.set()
        await _until(lambda: service.passes == 2)


async def test_wakes_do_not_raise_a_tenants_share() -> None:
    """FR-DEL-06: however many pointers a backlog sends, the other tenant keeps its slots."""
    service = _EndlessWork(["ten_big", "ten_small"])
    dispatcher = Dispatcher(service, max_in_flight=20, idle=30)  # type: ignore[arg-type]
    async with _running(dispatcher):
        for _ in range(10):
            dispatcher.wake(["ten_big"])
            await asyncio.sleep(0.005)
        assert service.claimed == {"ten_big": 10, "ten_small": 10}
        service.tenants = []  # so that the freed slots are not filled again
        service.release.set()


async def test_the_consumer_wakes_each_tenant_of_a_batch_then_commits() -> None:
    log: list[object] = []
    stop = asyncio.Event()

    class Woken:
        def wake(self, tenants: Iterable[str]) -> None:
            log.append(sorted(tenants))

    class Consumer:
        def __init__(self) -> None:
            self.batches: list[list[tuple[str, str]]] = [
                [("ten_b", "job1"), ("ten_a", "job2"), ("ten_b", "job3")],
                [],
            ]

        async def poll(self) -> list[tuple[str, str]]:
            batch = self.batches.pop(0)
            if not batch:
                stop.set()
            return batch

        async def commit(self) -> None:
            log.append("commit")

    await asyncio.wait_for(_consume_kafka(Woken(), Consumer(), stop), 2)  # type: ignore[arg-type]
    assert log == [["ten_a", "ten_b"], "commit"]  # nothing is committed for an empty batch
