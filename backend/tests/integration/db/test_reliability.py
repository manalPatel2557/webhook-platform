"""Reliability gates under failure (C.11.2; NFR-REL-01, 02, 04, 05; C.6.4 T3; DB-06).

Workers are killed by cancelling their sends mid-request (grace 0 s), as a crash would; a
PostgreSQL restart is simulated by terminating every worker connection, which is what the
worker sees when the server goes away. Lease expiry is moved forward instead of waited for.
Already covered elsewhere: the fenced late write (test_queue.py, an expired lease is taken
over) and the API's 503 while the database is down (api/test_messages.py).

Every test runs on both job queues (NFR-SCAL-02). The Kafka case needs a real broker in
WEBHOOK_KAFKA_BROKERS and is skipped without one; CI's integration-kafka job has it.
"""

import asyncio
import os
import socket
import time
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import ModuleType
from typing import Any
from urllib.parse import urlsplit

import asyncpg
import httpx
import pytest
from aiokafka.admin import AIOKafkaAdminClient, NewTopic

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import LEASE, Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.integrations.kafka_client import AiokafkaJobConsumer, AiokafkaQueueBroker
from webhooks.security.http_transport import PinnedTransport
from webhooks.security.mtls import client_ssl_from_env
from webhooks.services.outbox import OutboxRelay
from webhooks.worker.dispatcher import GRACE, Dispatcher
from webhooks.worker.main import _consume_kafka, every

from .conftest import (
    FakeGuard,
    FakeTransport,
    Shop,
    _dispatcher,
    _is,
    _job_to,
    _new_shop,
    _signed_endpoint,
    _status,
    _true,
    _until,
    _worker,
    running,
)

pytestmark = pytest.mark.usefixtures("only_our_jobs")

MESSAGES = 30
PARTITIONS = 12  # as in the Compose files


class PostgresQueue:
    """The dispatcher's poll finds due jobs in PostgreSQL: there is nothing to add."""

    async def join(self, workers: int) -> None:
        """Gets this many workers ready, before the jobs exist."""

    async def enqueue(self, jobs: list[str]) -> None:
        """What ingestion adds to the stored jobs."""

    @asynccontextmanager
    async def feeding(self, dispatcher: Dispatcher) -> AsyncIterator[None]:
        """The tasks a worker runs beside its dispatcher."""
        yield

    async def drained(self) -> None:
        """Returns once everything enqueued has come through the queue."""


class _Consumer(AiokafkaJobConsumer):
    def __init__(self, servers: str, topic: str, seen: set[str]) -> None:
        super().__init__(servers, topic=topic, group_id=topic, tls=client_ssl_from_env())
        self._seen = seen

    async def poll(self, *, timeout_ms: int = 250, max_records: int = 50) -> list[tuple[str, str]]:
        batch = await super().poll(timeout_ms=timeout_ms, max_records=max_records)
        self._seen.update(job for _, job in batch)
        return batch


class KafkaQueue(PostgresQueue):
    """Outbox, relay, a real broker and the consumer, wired as in worker/main.py."""

    def __init__(self, servers: str, uow: SqlUnitOfWork, owner: asyncpg.Connection) -> None:
        self._servers, self._uow, self._owner = servers, uow, owner
        self._topic = f"reliability.{new_id('msg')}"
        self._ready: list[_Consumer] = []
        self._jobs: set[str] = set()
        self._seen: set[str] = set()

    async def create_topic(self) -> None:
        admin = AIOKafkaAdminClient(
            bootstrap_servers=self._servers,
            security_protocol="SSL" if client_ssl_from_env() else "PLAINTEXT",
            ssl_context=client_ssl_from_env(),
        )
        await admin.start()
        try:
            await admin.create_topics([NewTopic(self._topic, PARTITIONS, 1)])

            async def known() -> bool:
                [topic] = await admin.describe_topics([self._topic])
                return len(topic["partitions"]) == PARTITIONS

            await _until(known, 30)
        finally:
            await admin.close()

    async def join(self, workers: int) -> None:
        # in the group before the jobs exist: else the poll delivers them before any pointer comes
        self._ready = [_Consumer(self._servers, self._topic, self._seen) for _ in range(workers)]
        await asyncio.gather(*(c.start() for c in self._ready))

    async def enqueue(self, jobs: list[str]) -> None:
        self._jobs.update(jobs)
        await self._owner.execute(
            "INSERT INTO job_outbox (tenant_id, job_id, endpoint_id, ordering_key)"
            " SELECT tenant_id, id, endpoint_id, ordering_key FROM delivery_jobs"
            " WHERE id = ANY($1)",
            jobs,
        )

    @asynccontextmanager
    async def feeding(self, dispatcher: Dispatcher) -> AsyncIterator[None]:
        consumer = self._ready.pop()
        broker = AiokafkaQueueBroker(self._servers, self._topic, tls=client_ssl_from_env())
        stop = asyncio.Event()
        tasks = [
            asyncio.create_task(
                every(0.5, OutboxRelay(self._uow, broker).run_once, "Outbox relay", stop)
            ),
            asyncio.create_task(_consume_kafka(dispatcher, consumer, stop)),
        ]
        try:
            yield
        finally:
            stop.set()
            await asyncio.wait_for(asyncio.gather(*tasks), 30)
            await broker.close()
            await consumer.close()

    async def drained(self) -> None:
        async def through() -> bool:
            left = await self._owner.fetchval(
                "SELECT count(*) FROM job_outbox WHERE job_id = ANY($1)", list(self._jobs)
            )
            return left == 0 and self._jobs <= self._seen

        await _until(through, 60)  # partitions of a worker that left are handed over first

    async def close(self) -> None:
        for consumer in self._ready:
            await consumer.close()


@pytest.fixture(params=["postgres", "kafka"])
async def queue_backend(
    request: pytest.FixtureRequest, uow: SqlUnitOfWork, owner: asyncpg.Connection
) -> AsyncIterator[PostgresQueue]:
    if request.param == "postgres":
        yield PostgresQueue()
        return
    servers = os.environ.get("WEBHOOK_KAFKA_BROKERS")
    if not servers:
        pytest.skip("set WEBHOOK_KAFKA_BROKERS to a real broker to run this on the Kafka queue")
    queue = KafkaQueue(servers, uow, owner)
    await queue.create_topic()
    yield queue
    await queue.close()


async def _accept(owner: asyncpg.Connection, shop: Shop, port: int) -> tuple[list[str], list[str]]:
    """MESSAGES accepted messages, each with one job to its own slow endpoint."""
    messages, jobs = [], []
    for _ in range(MESSAGES):
        one = Shop(shop.tenant, shop.app, new_id("msg"))
        await owner.execute(
            "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
            " VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
            one.tenant,
            one.message,
            one.app,
        )
        messages.append(one.message)
        jobs.append(await _job_to(owner, one, port, "/slow/0.2"))
    return messages, jobs


async def _drop_worker_connections(owner: asyncpg.Connection) -> int:
    dropped: int = await owner.fetchval(
        "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity"
        " WHERE usename = 'webhook_worker'"
    )
    return dropped


async def _all_succeeded(owner: asyncpg.Connection, jobs: list[str]) -> bool:
    done = await owner.fetchval(
        "SELECT count(*) FROM delivery_jobs WHERE id = ANY($1) AND status = 'succeeded'", jobs
    )
    return bool(done == len(jobs))


async def test_no_accepted_message_is_lost_when_workers_and_the_database_die(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    queue_backend: PostgresQueue,
) -> None:
    """NFR-REL-01, NFR-REL-02, NFR-REL-05: two workers under load; one is killed and the
    database connections drop twice; every accepted message still arrives, duplicates
    included only with the original `webhook-id`."""
    await queue_backend.join(2)
    messages, jobs = await _accept(owner, shop, chaos[1])
    await queue_backend.enqueue(jobs)
    steady, dying = _dispatcher(uow, "steady"), _dispatcher(uow, "dying", grace=0)
    async with queue_backend.feeding(steady), running(steady):
        async with queue_backend.feeding(dying), running(dying):
            await _until(lambda: _true(len(received) >= 5))
            assert await _drop_worker_connections(owner) > 0  # under load: some were in use
            await _until(lambda: _true(len(received) >= 15))
        await _drop_worker_connections(owner)
        await asyncio.sleep(1)  # steady's sends finish; what is still in flight is orphaned
        # NFR-REL-05 bound: no lease runs past 60 s, so the next claim pass after it takes over
        assert await owner.fetchval(
            "SELECT coalesce(bool_and(lease_until <= now() + $2), true) FROM delivery_jobs"
            " WHERE id = ANY($1) AND status = 'in_flight'",
            jobs,
            LEASE,
        )
        await owner.execute(
            "UPDATE delivery_jobs SET lease_until = now() - interval '1 s'"
            " WHERE id = ANY($1) AND status = 'in_flight'",
            jobs,
        )
        await _until(lambda: _all_succeeded(owner, jobs), 30)
        await queue_backend.drained()
    sent = Counter(r["webhook_id"] for r in received)
    assert set(sent) == set(messages)  # nothing lost, nothing invented
    assert sum(sent.values()) >= MESSAGES
    assert not await owner.fetchval(
        "SELECT count(*) FROM delivery_attempts WHERE job_id = ANY($1) AND finished_at IS NULL",
        jobs,
    )


async def test_on_stop_a_send_past_the_grace_is_released_in_time(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    queue_backend: PostgresQueue,
) -> None:
    """NFR-REL-04: after SIGTERM nothing new is claimed, and a send still running after the
    grace is cancelled, leaving its lease to expire for another worker (DB-06)."""
    assert GRACE < 30
    await queue_backend.join(1)
    slow = await _job_to(owner, shop, chaos[1], "/slow/3")
    await queue_backend.enqueue([slow])
    stop = asyncio.Event()
    dispatcher = _dispatcher(uow, grace=0.5)
    async with queue_backend.feeding(dispatcher):
        task = asyncio.create_task(dispatcher.run(stop))
        await _until(lambda: _true(bool(received)))
        stop.set()
        stopped = time.monotonic()
        later = await _job_to(owner, Shop(shop.tenant, shop.app, shop.message), chaos[1], "/ok")
        await queue_backend.enqueue([later])
        await asyncio.wait_for(task, 5)
        assert time.monotonic() - stopped < 1.5
        await queue_backend.drained()  # a pointer that arrives after the stop claims nothing
    assert await _status(owner, slow) == "in_flight"
    assert await _status(owner, later) == "pending"


async def test_toxiproxy_network_faults_lose_no_accepted_messages(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    queue_backend: PostgresQueue,
) -> None:
    """NFR-REL-01, NFR-REL-02: deliveries go through Toxiproxy with peer resets and latency;
    zero accepted messages are lost and every retry keeps the original `webhook-id`."""
    toxi_url = os.environ.get("TOXIPROXY_URL")
    if not toxi_url:
        if os.environ.get("CI"):
            pytest.fail("TOXIPROXY_URL must be set in CI")
        pytest.skip("set TOXIPROXY_URL to run Toxiproxy reliability tests")

    proxy_host = (
        os.environ.get("TOXIPROXY_PROXY_HOST") or urlsplit(toxi_url).hostname or "127.0.0.1"
    )
    upstream_host = os.environ.get("TOXIPROXY_UPSTREAM_HOST") or socket.gethostname()
    proxy_ip = socket.gethostbyname(proxy_host)
    proxy_port = 19000

    await queue_backend.join(1)
    messages: list[str] = []
    jobs: list[str] = []
    for _ in range(15):
        one = Shop(shop.tenant, shop.app, new_id("msg"))
        await owner.execute(
            "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
            " VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
            one.tenant,
            one.message,
            one.app,
        )
        endpoint = await _signed_endpoint(owner, one)
        await owner.execute(
            "UPDATE endpoints SET url = $2 WHERE id = $1",
            endpoint,
            f"http://{proxy_host}:{proxy_port}/ok",
        )
        job_id = await owner.fetchval(
            "SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint
        )
        jobs.append(str(job_id))
        messages.append(one.message)
    await queue_backend.enqueue(jobs)

    service = _worker(uow, "toxi", guard=FakeGuard(address=proxy_ip), transport=PinnedTransport())
    dispatcher = Dispatcher(service, idle=0.05)
    async with httpx.AsyncClient(base_url=toxi_url, timeout=5.0) as toxi:
        await toxi.delete("/proxies/chaos")
        res = await toxi.post(
            "/proxies",
            json={
                "name": "chaos",
                "listen": f"0.0.0.0:{proxy_port}",
                "upstream": f"{upstream_host}:{chaos[1]}",
                "enabled": True,
            },
        )
        assert res.status_code == 201, res.text
        try:
            # Reset downstream connections on 50% of responses and inject latency
            r1 = await toxi.post(
                "/proxies/chaos/toxics",
                json={
                    "name": "reset",
                    "type": "reset_peer",
                    "stream": "downstream",
                    "toxicity": 0.5,
                    "attributes": {"timeout": 10},
                },
            )
            r2 = await toxi.post(
                "/proxies/chaos/toxics",
                json={
                    "name": "slow",
                    "type": "latency",
                    "stream": "downstream",
                    "toxicity": 1.0,
                    "attributes": {"latency": 80, "jitter": 40},
                },
            )
            assert r1.status_code == 200
            assert r2.status_code == 200
            async with queue_backend.feeding(dispatcher), running(dispatcher):
                await _until(
                    lambda: _true(len(received) >= 8),
                    15,
                )
                # Drop the peer-reset fault (latency remains) and expedite any retrying jobs
                await toxi.delete("/proxies/chaos/toxics/reset")
                await owner.execute(
                    "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 s'"
                    " WHERE id = ANY($1) AND status = 'retrying'",
                    jobs,
                )
                await _until(lambda: _all_succeeded(owner, jobs), 30)
                await queue_backend.drained()
        finally:
            await toxi.delete("/proxies/chaos")

    sent = Counter(r["webhook_id"] for r in received)
    assert set(sent) == set(messages)
    assert sum(sent.values()) >= len(messages)


class _HangingTransport(FakeTransport):
    """Sends to failing.example.com hang until `release` is set, then time out."""

    def __init__(self) -> None:
        super().__init__()
        self.release = asyncio.Event()
        self.hanging = 0

    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        if "failing.example.com" in url:
            self.hanging += 1
            await self.release.wait()
            return Outcome(15000, ErrorClass.TIMEOUT)
        return await super().post(url, address, headers, body, capture=capture)


async def test_one_tenants_failing_endpoints_do_not_hold_another_tenants_job(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    queue_backend: PostgresQueue,
) -> None:
    """NFR-REL-03: one tenant, alone at first, has more hanging sends than the worker has slots;
    another tenant's job is still delivered before any of them ends."""
    await queue_backend.join(1)
    failing: list[str] = []
    for _ in range(3):
        endpoint = await _signed_endpoint(owner, shop, 10, "https://failing.example.com/h")
        rows = await owner.fetch("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
        failing += [r["id"] for r in rows]
    await queue_backend.enqueue(failing)
    transport = _HangingTransport()
    dispatcher = Dispatcher(_worker(uow, transport=transport), max_in_flight=20, idle=0.05)
    async with queue_backend.feeding(dispatcher), running(dispatcher):
        try:
            await _until(lambda: _true(transport.hanging >= 18))
            other = await _new_shop(owner)
            endpoint = await _signed_endpoint(owner, other)
            job = await owner.fetchval(
                "SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint
            )
            await queue_backend.enqueue([job])
            await _until(lambda: _is(owner, job, "succeeded"))
            assert transport.hanging == 18  # still hanging, and no more than its cap
            await queue_backend.drained()
        finally:
            transport.release.set()

        async def failed() -> bool:
            n = await owner.fetchval(
                "SELECT count(*) FROM delivery_jobs WHERE id = ANY($1) AND status = 'retrying'"
                " AND last_error_class = 'timeout'",
                failing,
            )
            return bool(n >= 18)

        await _until(failed)
