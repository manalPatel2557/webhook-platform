"""Shared fixtures and fakes for the queue and worker tests (C.5.9, C.6.4)."""

import asyncio
import importlib.util
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.core.errors import (
    KeyProviderUnavailableError,
    WebhookError,
)
from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.ports import Transport, UnitOfWork
from webhooks.domain.retry_classes import ErrorClass, parse_retry_class_table
from webhooks.domain.secrets import SealedSecret, context
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.http_transport import PinnedTransport
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.services.delivery import DeliveryService
from webhooks.worker.dispatcher import Dispatcher

from ..conftest import _url

BACKEND = Path(__file__).parents[3]
TABLE = parse_retry_class_table((BACKEND / "config" / "retry_classes.toml").read_text())
OK = Outcome(12, status_code=200)


def _http(code: int, *retry_after: str) -> Outcome:
    return Outcome(12, ErrorClass.HTTP, code, retry_after)


@dataclass
class Shop:
    tenant: str
    app: str
    message: str


@pytest.fixture
async def uow(database: None) -> AsyncIterator[SqlUnitOfWork]:
    engine = create_async_engine(_url("WORKER", "webhooks_test"), pool_size=10)
    yield SqlUnitOfWork(engine)
    await engine.dispose()


async def _new_shop(owner: asyncpg.Connection) -> Shop:
    """A tenant of its own, with an application and one message."""
    s = Shop(new_id("ten"), new_id("app"), new_id("msg"))
    await owner.execute("SELECT * FROM maintain_attempt_partitions(current_date, 1, 90)")
    await owner.execute("INSERT INTO tenants (id, name) VALUES ($1, 'Shop')", s.tenant)
    await owner.execute(
        "INSERT INTO applications (tenant_id, id, name) VALUES ($1, $2, 'a')", s.tenant, s.app
    )
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
        " VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
        s.tenant,
        s.message,
        s.app,
    )
    return s


@pytest.fixture
async def shop(owner: asyncpg.Connection) -> Shop:
    return await _new_shop(owner)


async def _endpoint(
    owner: asyncpg.Connection, shop: Shop, jobs: int, url: str = "https://hooks.example.com/h"
) -> str:
    endpoint = new_id("ep")
    await owner.execute(
        "INSERT INTO endpoints (tenant_id, id, application_id, url) VALUES ($1, $2, $3, $4)",
        shop.tenant,
        endpoint,
        shop.app,
        url,
    )
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
        " next_attempt_at) SELECT $1, id, $2, $3, 'pending', now() - interval '1 second'"
        " FROM unnest($4::text[]) AS id",
        shop.tenant,
        shop.message,
        endpoint,
        [new_id("job") for _ in range(jobs)],
    )
    return endpoint


class FakeGuard:
    def __init__(self, refusal: WebhookError | None = None, address: str = "203.0.113.7") -> None:
        self._refusal = refusal
        self._address = address

    async def check(self, url: str) -> list[str]:
        if self._refusal is not None:
            raise self._refusal
        return [self._address]


class FakeTransport:
    def __init__(self, outcome: Outcome = OK) -> None:
        self.outcome = outcome
        self.sent: list[tuple[str, str, dict[str, str], bytes]] = []
        self.captured: list[bool] = []

    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        self.sent.append((url, address, headers, body))
        self.captured.append(capture)
        return self.outcome


class DownCipher(EnvelopeCipher):
    async def open(self, sealed: SealedSecret, context: bytes) -> bytes:
        raise KeyProviderUnavailableError("provider timed out")


CIPHER = EnvelopeCipher(LocalKeyProvider(bytes(32)))


def _worker(
    uow: UnitOfWork,
    name: str = "w1",
    *,
    guard: FakeGuard | None = None,
    transport: Transport | None = None,
    cipher: EnvelopeCipher = CIPHER,
) -> DeliveryService:
    return DeliveryService(
        uow,
        name,
        TABLE,
        cipher=cipher,
        guard=guard or FakeGuard(),
        transport=transport or FakeTransport(),
        sign=signature_header,
        clock=SystemClock(),
        jitter=lambda: 0.0,
    )


async def _job(owner: asyncpg.Connection, job: str) -> asyncpg.Record:
    row: asyncpg.Record = await owner.fetchrow("SELECT * FROM delivery_jobs WHERE id = $1", job)
    return row


async def _attempts(owner: asyncpg.Connection, job: str) -> list[asyncpg.Record]:
    rows: list[asyncpg.Record] = await owner.fetch(
        "SELECT * FROM delivery_attempts WHERE job_id = $1 ORDER BY attempt_number", job
    )
    return rows


# ---------------------------------------------------------------- one whole attempt (C.7.8)

SECRET = bytes(range(32))


async def _signed_endpoint(
    owner: asyncpg.Connection, shop: Shop, jobs: int = 1, url: str = "https://hooks.example.com/h"
) -> str:
    endpoint = await _endpoint(owner, shop, jobs, url)
    sealed = await CIPHER.seal(SECRET, context(shop.tenant, endpoint, 1))
    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
        " nonce, wrapped_data_key, data_key_id, valid_from)"
        " VALUES ($1, $2, 1, 'v1', $3, $4, $5, $6, now() - interval '1 min')",
        shop.tenant,
        endpoint,
        sealed.ciphertext,
        sealed.nonce,
        sealed.wrapped_data_key,
        sealed.data_key_id,
    )
    return endpoint


# ---------------------------------------------------------------- the loop and the receiver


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


@pytest.fixture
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


async def _is(owner: asyncpg.Connection, job: str, status: str) -> bool:
    return await _status(owner, job) == status


async def _true(value: bool) -> bool:
    return value
