"""Integration tests for Kafka outbox + fencing (NFR-SCAL-02) & Kafka destinations (FR-DST-01)."""

import json
from collections.abc import Sequence

import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.endpoints import KIND_KAFKA
from webhooks.domain.messages import Accepted, OutboxEntry, kafka_partition_key
from webhooks.domain.secrets import SealedSecret, destination_context
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.services.delivery import DeliveryService
from webhooks.services.outbox import OutboxRelay

from ..conftest import _url
from .conftest import CIPHER, TABLE, FakeGuard, Shop, _endpoint, _signed_endpoint


class _MemoryBroker:
    def __init__(self, *, fail: bool = False) -> None:
        self.published: list[OutboxEntry] = []
        self.fail = fail

    async def publish(self, entries: Sequence[OutboxEntry]) -> None:
        if self.fail:
            raise RuntimeError("kafka unavailable")
        self.published.extend(entries)


class _FakeKafkaDest:
    def __init__(self) -> None:
        self.records: list[dict[str, object]] = []

    async def send(
        self,
        brokers: Sequence[str],
        *,
        topic: str,
        key: bytes,
        value: bytes,
        headers: dict[str, str],
        sasl_username: str | None = None,
        sasl_password: str | None = None,
        use_tls: bool = False,
    ) -> Outcome:
        self.records.append(
            {
                "brokers": list(brokers),
                "topic": topic,
                "key": key,
                "value": value,
                "headers": headers,
            }
        )
        return Outcome(4, None, status_code=200)


class _UnusedTransport:
    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        raise AssertionError("HTTP transport should not be called for Kafka endpoints")


async def test_outbox_relay_preserves_partition_order_and_fencing_blocks_duplicate_claim(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    ep = await _endpoint(owner, shop, 0, "https://receiver.example/k")
    now = SystemClock().now()
    msg = Accepted(new_id("msg"), "order.paid", now, 1)
    api_engine = create_async_engine(_url("APP", "webhooks_test"))  # ingestion is the API's
    try:
        async with SqlUnitOfWork(api_engine).begin(tenant_id=shop.tenant) as repos:
            await repos.ingestion.add_message(shop.app, msg, b'{"ok":1}', None, "acct-42")
            await repos.ingestion.add_jobs(
                msg.id, [ep], now, ordering_key="acct-42", write_outbox=True
            )
    finally:
        await api_engine.dispose()

    failing = _MemoryBroker(fail=True)
    assert await OutboxRelay(uow, failing).run_once() == 0

    broker = _MemoryBroker()
    count = await OutboxRelay(uow, broker).run_once()
    assert count >= 1
    matching = [e for e in broker.published if e.endpoint_id == ep]
    assert len(matching) == 1
    assert (
        kafka_partition_key(shop.tenant, ep, matching[0].ordering_key)
        == f"{shop.tenant}:{ep}:acct-42"
    )
    # Already marked published: second relay does not double-publish.
    assert await OutboxRelay(uow, broker).run_once() == 0

    # Fenced Kafka claim allows only one worker to hold the job lease.
    w1 = DeliveryService(
        uow,
        "w-1",
        TABLE,
        cipher=EnvelopeCipher(LocalKeyProvider(b"k" * 32)),
        guard=FakeGuard(),
        transport=_UnusedTransport(),
        sign=signature_header,
        clock=SystemClock(),
    )
    w2 = DeliveryService(
        uow,
        "w-2",
        TABLE,
        cipher=EnvelopeCipher(LocalKeyProvider(b"k" * 32)),
        guard=FakeGuard(),
        transport=_UnusedTransport(),
        sign=signature_header,
        clock=SystemClock(),
    )
    lease1 = await w1.claim_job(shop.tenant, matching[0].job_id)
    assert lease1 is not None
    assert await w2.claim_job(shop.tenant, matching[0].job_id) is None


async def test_kafka_destination_checks_ssrf_and_produces_signed_record(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    cipher = CIPHER
    ep = await _signed_endpoint(owner, shop, 0, "kafka://broker.example.com:9092/webhooks-out")
    dest_cfg = {
        "brokers": ["broker.example.com:9092"],
        "topic": "webhooks-out",
        "sasl_username": None,
        "sasl_password": None,
        "tls": False,
    }
    sealed: SealedSecret = await cipher.seal(
        json.dumps(dest_cfg).encode(), destination_context(shop.tenant, ep)
    )
    await owner.execute(
        "UPDATE endpoints SET kind = $2, destination_ciphertext = $3, destination_nonce = $4,"
        " destination_wrapped_key = $5, destination_key_id = $6 WHERE id = $1",
        ep,
        KIND_KAFKA,
        sealed.ciphertext,
        sealed.nonce,
        sealed.wrapped_data_key,
        sealed.data_key_id,
    )
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status, ordering_key)"
        " VALUES ($1, $2, $3, $4, 'pending', 'cust_7')",
        shop.tenant,
        job,
        shop.message,
        ep,
    )

    fake_kafka = _FakeKafkaDest()
    svc = DeliveryService(
        uow,
        "w-kafka",
        TABLE,
        cipher=cipher,
        guard=FakeGuard(),
        transport=_UnusedTransport(),
        sign=signature_header,
        clock=SystemClock(),
        kafka=fake_kafka,
    )
    lease = await svc.claim_job(shop.tenant, job)
    assert lease is not None
    assert await svc.deliver(lease) is True
    [rec] = fake_kafka.records
    assert rec["topic"] == "webhooks-out"
    assert rec["key"] == b"cust_7"
    assert rec["value"] == b"{}"
    hdrs = rec["headers"]
    assert isinstance(hdrs, dict)
    assert hdrs["webhook-id"] == shop.message
    assert hdrs["webhook-signature"].startswith("v1,")


async def test_claim_job_honours_the_endpoint_rate_limit(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    """FR-END-04 on the Kafka claim path: a 1/s endpoint leases one job per second."""
    ep = await _endpoint(owner, shop, 2)
    await owner.execute("UPDATE endpoints SET rate_limit = 1 WHERE id = $1", ep)
    jobs = [
        r["id"]
        for r in await owner.fetch("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", ep)
    ]
    svc = DeliveryService(
        uow,
        "w-rate",
        TABLE,
        cipher=CIPHER,
        guard=FakeGuard(),
        transport=_UnusedTransport(),
        sign=signature_header,
        clock=SystemClock(),
    )
    assert await svc.claim_job(shop.tenant, jobs[0]) is not None
    assert await svc.claim_job(shop.tenant, jobs[1]) is None
