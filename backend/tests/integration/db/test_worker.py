"""The worker loop end to end: PostgreSQL, the real pinned transport and the chaos receiver
(C.5.9, C.6.4; FR-DEL-01, FR-DEL-05, FR-DEL-14, NFR-REL-02, NFR-REL-04).

The URL check is faked to answer 127.0.0.1, because the real one rightly refuses it.
"""

import asyncio
import importlib.util
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from types import ModuleType
from typing import Any

import asyncpg
import pytest

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import format_secret
from webhooks.security.http_transport import PinnedTransport
from webhooks.worker.dispatcher import Dispatcher

from .conftest import BACKEND, SECRET, FakeGuard, Shop, _attempts, _job, _signed_endpoint, _worker


@pytest.fixture(scope="module")
def chaos() -> Iterator[tuple[ModuleType, int]]:
    path = BACKEND.parent / "tools" / "chaos-receiver" / "receiver.py"
    spec = importlib.util.spec_from_file_location("chaos_receiver", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server = module.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield module, server.server_address[1]
    server.shutdown()


@pytest.fixture(autouse=True)
async def only_our_jobs(owner: asyncpg.Connection) -> None:
    """The loop serves every tenant with due work, so drop what earlier tests left behind."""
    await owner.execute("DELETE FROM delivery_attempts")
    await owner.execute("DELETE FROM delivery_jobs")


@pytest.fixture
def received(chaos: tuple[ModuleType, int]) -> list[dict[str, Any]]:
    log: list[dict[str, Any]] = chaos[0].Receiver.log
    log.clear()
    return log


async def _until(check: Callable[[], Awaitable[bool]], seconds: float = 10) -> None:
    async with asyncio.timeout(seconds):
        while not await check():
            await asyncio.sleep(0.05)


async def _job_to(owner: asyncpg.Connection, shop: Shop, port: int, path: str) -> str:
    endpoint = await _signed_endpoint(owner, shop)
    await owner.execute(
        "UPDATE endpoints SET url = $2 WHERE id = $1", endpoint, f"http://127.0.0.1:{port}{path}"
    )
    job: str = await owner.fetchval("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
    return job


def _dispatcher(uow: SqlUnitOfWork, name: str = "w1", **options: float) -> Dispatcher:
    service = _worker(uow, name, guard=FakeGuard(address="127.0.0.1"), transport=PinnedTransport())
    return Dispatcher(service, idle=0.05, **options)


@asynccontextmanager
async def running(dispatcher: Dispatcher) -> AsyncIterator[asyncio.Event]:
    """Runs the loop; leaving the block sends the SIGTERM equivalent and waits for it."""
    stop = asyncio.Event()
    task = asyncio.create_task(dispatcher.run(stop))
    try:
        yield stop
    finally:
        stop.set()
        await asyncio.wait_for(task, 30)


async def _status(owner: asyncpg.Connection, job: str) -> str:
    return str((await _job(owner, job))["status"])


async def test_delivers_a_signed_webhook(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHAOS_SECRET", format_secret(SECRET))
    job = await _job_to(owner, shop, chaos[1], "/ok?shop=1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _is(owner, job, "succeeded"))
    [request] = received
    assert (request["path"], request["webhook_id"], request["body"]) == (
        "/ok?shop=1",
        shop.message,
        "{}",
    )
    assert request["host"] == f"127.0.0.1:{chaos[1]}"
    assert request["signature_valid"] is True


async def test_no_transaction_is_open_while_the_receiver_is_slow(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """FR-DEL-14 with a 2 s hold instead of 15 s: the property, not the duration, is tested."""
    job = await _job_to(owner, shop, chaos[1], "/slow/2")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
        await asyncio.sleep(0.2)
        open_transactions = await owner.fetchval(
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE usename = 'webhook_worker' AND xact_start IS NOT NULL"
        )
        assert open_transactions == 0
        assert await _status(owner, job) == "in_flight"
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_the_lease_is_renewed_while_the_request_runs(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    job = await _job_to(owner, shop, chaos[1], "/slow/1.5")
    lease = "SELECT lease_until FROM delivery_jobs WHERE id = $1"
    async with running(_dispatcher(uow, renew_every=0.5)):
        await _until(lambda: _true(bool(received)))
        first = await owner.fetchval(lease, job)
        await asyncio.sleep(0.8)
        assert await owner.fetchval(lease, job) > first
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_stop_lets_the_send_in_flight_finish(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """NFR-REL-04: after SIGTERM nothing new is claimed and the send in flight is recorded."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "succeeded"


async def test_a_killed_worker_job_is_taken_over_with_the_same_webhook_id(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """C.6.4 "worker killed during the request", NFR-REL-02 and NFR-REL-05: a grace of 0 s
    cancels the send mid-request, as a crash would; its lease then runs out."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow, "dying", grace=0)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "in_flight"
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 s' WHERE id = $1", job
    )
    async with running(_dispatcher(uow, "rescuer")):
        await _until(lambda: _is(owner, job, "succeeded"))
    first, second = await _attempts(owner, job)
    assert (first["error_class"], first["worker_id"]) == ("lease_expired", "dying")
    assert (second["status_code"], second["worker_id"]) == (200, "rescuer")
    assert [r["webhook_id"] for r in received] == [shop.message, shop.message]


async def _is(owner: asyncpg.Connection, job: str, status: str) -> bool:
    return await _status(owner, job) == status


async def _true(value: bool) -> bool:
    return value
