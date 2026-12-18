"""Kafka, Valkey and an S3 store for real: TLS, credentials, outages and recovery.

Run by scripts/live-infra.sh, which starts the services as the Compose files do and puts
Toxiproxy on the line to each of them; skipped everywhere else (NFR-SCAL-02, NFR-SEC-08,
FR-OPS-05, FR-OPS-09).
"""

import asyncio
import gzip
import logging
import os
import ssl
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest
from aiokafka.errors import KafkaError

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.messages import OutboxEntry
from webhooks.domain.retry_classes import ErrorClass
from webhooks.domain.secrets import archive_context
from webhooks.integrations.kafka_client import AiokafkaJobConsumer, AiokafkaQueueBroker
from webhooks.integrations.valkey import ValkeyRateLimiter
from webhooks.security.mtls import client_ssl_from_env
from webhooks.security.s3_client import HttpxObjectStorage
from webhooks.security.ssrf import SsrfGuard
from webhooks.services.maintenance import (
    ArchiveConfig,
    MaintenanceService,
    archive_object_key,
    unpack_archive_blob,
)
from webhooks.services.outbox import OutboxRelay
from webhooks.worker.dispatcher import Dispatcher
from webhooks.worker.main import _consume_kafka

from .conftest import CIPHER, FakeTransport, Shop, _signed_endpoint, _worker, running

pytestmark = pytest.mark.skipif(
    os.environ.get("WEBHOOK_LIVE_INFRA") != "true", reason="run by scripts/live-infra.sh"
)
BROKERS = "kafka:29092"
VALKEY = (
    "rediss://valkey:6379/0?ssl_ca_certs=/certs/ca.crt"
    "&ssl_certfile=/certs/tls.crt&ssl_keyfile=/certs/tls.key"
)
PORTS = {"kafka": 29092, "valkey": 6379, "seaweedfs": 8333}
Switch = Callable[[str, bool], Awaitable[None]]


@pytest.fixture
async def line() -> AsyncIterator[Switch]:
    """`await line("kafka", False)` cuts every connection to Kafka; True brings it back."""
    async with httpx.AsyncClient(base_url=os.environ["TOXIPROXY_URL"]) as api:

        async def switch(name: str, up: bool) -> None:
            (await api.post(f"/proxies/{name}", json={"enabled": up})).raise_for_status()

        known = (await api.get("/proxies")).json()
        for name, port in PORTS.items():
            if name in known:
                await switch(name, True)
                continue
            body = {"name": name, "listen": f"0.0.0.0:{port}", "upstream": f"{name}:{port}"}
            (await api.post("/proxies", json=body)).raise_for_status()
        yield switch
        for name in PORTS:
            await switch(name, True)


async def _eventually(check: Callable[[], Awaitable[bool]], seconds: float = 60) -> None:
    async with asyncio.timeout(seconds):
        while not await check():
            await asyncio.sleep(0.2)


def _topic() -> str:
    return f"live.{new_id('msg')}"


async def _queue(owner: asyncpg.Connection, shop: Shop, endpoint: str) -> list[str]:
    """Puts every job of the endpoint in the outbox, as ingestion does."""
    jobs = [
        r["id"]
        for r in await owner.fetch("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
    ]
    await owner.execute(
        "INSERT INTO job_outbox (tenant_id, job_id, endpoint_id) SELECT $1, j, $2 FROM"
        " unnest($3::text[]) j",
        shop.tenant,
        endpoint,
        jobs,
    )
    return jobs


async def _waiting(owner: asyncpg.Connection, shop: Shop) -> int:
    count: int = await owner.fetchval(
        "SELECT count(*) FROM job_outbox WHERE tenant_id = $1", shop.tenant
    )
    return count


# ---------------------------------------------------------------- Kafka


async def _ready(topic: str) -> None:
    """The broker answers: it needs some seconds after its container starts."""

    async def up() -> bool:
        broker = AiokafkaQueueBroker(BROKERS, topic, tls=client_ssl_from_env())
        try:
            await broker.start()
        except KafkaError:
            return False
        finally:
            await broker.close()
        return True

    await _eventually(up, 90)


async def test_kafka_refuses_clients_without_a_certificate(line: Switch) -> None:
    topic = _topic()
    await _ready(topic)
    no_certificate = ssl.create_default_context(cafile=os.environ["WEBHOOK_MTLS_CA"])
    for context in (None, no_certificate):
        broker = AiokafkaQueueBroker(BROKERS, topic, tls=context)
        with pytest.raises((KafkaError, ssl.SSLError, OSError)):
            async with asyncio.timeout(45):
                await broker.publish([OutboxEntry(1, "ten", "job", "ep", None)])
        await broker.close()


async def test_kafka_outage_keeps_the_outbox_and_everything_arrives_afterwards(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, line: Switch
) -> None:
    topic = _topic()
    await _ready(topic)
    tls = client_ssl_from_env()
    broker = AiokafkaQueueBroker(BROKERS, topic, tls=tls)
    consumer = AiokafkaJobConsumer(BROKERS, topic=topic, group_id=topic, tls=tls)
    relay = OutboxRelay(uow, broker)
    seen: set[str] = set()

    async def all_seen(jobs: set[str]) -> bool:
        seen.update(job for tenant, job in await consumer.poll() if tenant == shop.tenant)
        return jobs <= seen

    try:
        before = await _queue(owner, shop, await _signed_endpoint(owner, shop, 3))
        await relay.run_once()
        assert await _waiting(owner, shop) == 0  # published rows are gone
        await _eventually(lambda: all_seen(set(before)))

        await line("kafka", False)
        during = await _queue(owner, shop, await _signed_endpoint(owner, shop, 3))
        await relay.run_once()  # logs, does not raise
        assert await _waiting(owner, shop) == 3

        await line("kafka", True)  # the same producer and consumer find their way back

        async def sent() -> bool:
            await relay.run_once()
            return await _waiting(owner, shop) == 0

        await _eventually(sent)
        await _eventually(lambda: all_seen(set(during)))
    finally:
        await broker.close()
        await consumer.close()


async def test_a_worker_starting_while_kafka_is_down_connects_later(line: Switch) -> None:
    topic = _topic()
    await _ready(topic)
    await line("kafka", False)
    broker = AiokafkaQueueBroker(BROKERS, topic, tls=client_ssl_from_env())
    entry = OutboxEntry(1, "ten", "job", "ep", None)
    with pytest.raises((KafkaError, OSError)):
        await broker.publish([entry])
    await line("kafka", True)
    await broker.publish([entry])
    await broker.close()


class _SlowTransport(FakeTransport):
    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        await asyncio.sleep(1.0)
        return await super().post(url, address, headers, body, capture=capture)


@pytest.mark.usefixtures("only_our_jobs")
async def test_kafka_pointers_wake_the_dispatcher_and_are_committed(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, line: Switch
) -> None:
    """The dispatcher idles for a minute here, so only the pointers can start these deliveries.
    Endpoints that take a second to answer must not hold up the rest of the batch."""
    topic = _topic()
    await _ready(topic)
    tls = client_ssl_from_env()
    consumer = AiokafkaJobConsumer(BROKERS, topic=topic, group_id=topic, tls=tls)
    stop = asyncio.Event()
    jobs: list[str] = []
    dispatcher = Dispatcher(_worker(uow, transport=_SlowTransport()), idle=60)

    async def done() -> bool:
        n = await owner.fetchval(
            "SELECT count(*) FROM delivery_jobs WHERE id = ANY($1) AND status = 'succeeded'", jobs
        )
        return bool(n == len(jobs))

    async with running(dispatcher):
        await asyncio.sleep(1)  # its first pass is over: the jobs below are found only by a wake
        for _ in range(20):
            jobs += await _queue(owner, shop, await _signed_endpoint(owner, shop, 1))
        broker = AiokafkaQueueBroker(BROKERS, topic, tls=tls)
        await OutboxRelay(uow, broker).run_once()
        await broker.close()
        await consumer.start()
        consuming = asyncio.create_task(_consume_kafka(dispatcher, consumer, stop))
        try:
            await _eventually(done, 15)  # one at a time would take 20 s
        finally:
            stop.set()
            await consuming
            await consumer.close()
    later = AiokafkaJobConsumer(BROKERS, topic=topic, group_id=topic, tls=tls)
    try:
        for _ in range(8):  # joins the same group: every pointer was committed
            assert await later.poll(timeout_ms=500) == []
    finally:
        await later.close()


# ---------------------------------------------------------------- S3


def _archive() -> ArchiveConfig:
    config = ArchiveConfig.from_env()
    assert config is not None
    assert config.allow_private
    return config


async def test_the_store_checks_credentials(line: Switch) -> None:
    config, storage = _archive(), HttpxObjectStorage()
    guard = SsrfGuard(allow_http=True, allow_private=True)
    [address, *_] = await guard.check(config.endpoint_url)

    async def put(secret: str) -> Outcome:
        return await storage.put_object(
            config.endpoint_url,
            address,
            bucket=config.bucket,
            region=config.region,
            access_key=config.access_key,
            secret_key=secret,
            key="live/probe.json",
            body=b"{}",
            metadata={"webhook-id": "msg_1"},
        )

    async def stored() -> bool:  # the store and its bucket need some seconds at the start
        return (await put(config.secret_key)).error is None

    await _eventually(stored)
    refused = await put("wrong")
    assert (refused.error, refused.status_code) == (ErrorClass.HTTP, 403)
    async with httpx.AsyncClient() as anonymous:
        url = f"{config.endpoint_url}/{config.bucket}/live/probe.json"
        assert (await anonymous.get(url)).status_code == 403
    await line("seaweedfs", False)
    assert (await put(config.secret_key)).error is ErrorClass.CONNECT


async def test_old_messages_stay_until_the_store_has_their_archive(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, line: Switch
) -> None:
    config, storage = _archive(), HttpxObjectStorage()
    guard = SsrfGuard(allow_http=True, allow_private=True)
    config = replace(config, prefix=f"live-{shop.tenant}")
    old, day = new_id("msg"), datetime.now(UTC) - timedelta(days=45)
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size,"
        " created_at) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2, $4)",
        shop.tenant,
        old,
        shop.app,
        day,
    )
    service = MaintenanceService(
        uow, 30, cipher=CIPHER, storage=storage, guard=guard, archive=config
    )

    async def kept() -> bool:
        return bool(await owner.fetchval("SELECT count(*) FROM messages WHERE id = $1", old))

    await line("seaweedfs", False)
    await service.run_once()
    assert await kept()

    await line("seaweedfs", True)
    await service.run_once()
    assert not await kept()
    [address, *_] = await guard.check(config.endpoint_url)
    blob = await storage.get_object(
        config.endpoint_url,
        address,
        bucket=config.bucket,
        region=config.region,
        access_key=config.access_key,
        secret_key=config.secret_key,
        key=archive_object_key(config.prefix, shop.tenant, day.date()),
    )
    assert blob is not None
    tenant, date, sealed = unpack_archive_blob(blob)
    plain = gzip.decompress(await CIPHER.open(sealed, archive_context(tenant, date)))
    assert old.encode() in plain


# ---------------------------------------------------------------- Valkey


async def test_valkey_limits_over_mtls_and_fails_open_when_it_is_away(
    line: Switch, caplog: pytest.LogCaptureFixture
) -> None:
    bucket = new_id("msg")
    limiter = ValkeyRateLimiter(VALKEY)
    no_certificate = ValkeyRateLimiter("rediss://valkey:6379/0?ssl_ca_certs=/certs/ca.crt")
    try:
        with caplog.at_level(logging.WARNING):
            hits = [await limiter.hit(bucket, 2, 3600) for _ in range(3)]
        assert hits[:2] == [None, None]
        assert hits[2] is not None
        assert not caplog.records

        assert await no_certificate.hit(bucket, 2, 3600) is None  # refused: nothing counted
        assert "unavailable" in caplog.text

        await line("valkey", False)
        began = time.monotonic()
        assert await limiter.hit(bucket, 2, 3600) is None
        assert time.monotonic() - began < 3  # an outage must not hang requests

        await line("valkey", True)
        assert await limiter.hit(bucket, 2, 3600) is not None  # the count survived
    finally:
        await limiter.close()
        await no_certificate.close()
