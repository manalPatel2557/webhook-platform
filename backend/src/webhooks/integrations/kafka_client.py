"""Apache Kafka adapters over aiokafka (Apache-2.0, zero paid tooling):
- `AiokafkaQueueBroker` / `AiokafkaJobConsumer` (NFR-SCAL-02): internal delivery pointer queue.
- `AiokafkaDestinationClient` (FR-DST-01): produces 1 record per message to external Kafka.
"""

import asyncio
import json
import ssl
import time
from collections.abc import Sequence
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.errors import KafkaError, KafkaTimeoutError

from webhooks.domain.delivery import Outcome
from webhooks.domain.messages import OutboxEntry, kafka_partition_key
from webhooks.domain.retry_classes import ErrorClass

DELIVERY_TOPIC = "webhooks.deliveries"
REQUEST_TIMEOUT_MS = 10_000


def _internal(tls: ssl.SSLContext | None) -> dict[str, Any]:
    """The platform's own broker: mutual TLS if internal certificates are set (NFR-SEC-08)."""
    return {"security_protocol": "SSL" if tls else "PLAINTEXT", "ssl_context": tls}


class AiokafkaQueueBroker:
    """Publishes OutboxEntry pointers onto Kafka partitioned by `(tenant, endpoint, order)`."""

    def __init__(
        self,
        bootstrap_servers: str,
        topic: str = DELIVERY_TOPIC,
        *,
        tls: ssl.SSLContext | None = None,
    ) -> None:
        self._servers = bootstrap_servers
        self._topic = topic
        self._tls = tls
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        if self._producer is None:
            producer = AIOKafkaProducer(
                bootstrap_servers=self._servers,
                acks="all",
                # not idempotent: aiokafka then retries forever, and an outage would hang the relay;
                # a pointer sent twice is ignored by the fenced claim
                request_timeout_ms=REQUEST_TIMEOUT_MS,
                **_internal(self._tls),
            )
            try:
                await producer.start()
            except BaseException:  # the broker is down: leave no half-open client behind
                await producer.stop()
                raise
            self._producer = producer

    async def publish(self, entries: Sequence[OutboxEntry]) -> None:
        if not entries:
            return
        await self.start()
        assert self._producer is not None
        sent = []
        for e in entries:
            key = kafka_partition_key(e.tenant_id, e.endpoint_id, e.ordering_key).encode()
            payload = json.dumps(
                {"tenant_id": e.tenant_id, "job_id": e.job_id, "seq": e.seq},
                separators=(",", ":"),
            ).encode()
            sent.append(await self._producer.send(self._topic, value=payload, key=key))
        await asyncio.gather(*sent)  # every one acknowledged, or the whole batch is sent again

    async def close(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None


class AiokafkaJobConsumer:
    """Consumes `(tenant_id, job_id)` pointers from Kafka for fenced PostgreSQL claim."""

    def __init__(
        self,
        bootstrap_servers: str,
        *,
        topic: str = DELIVERY_TOPIC,
        group_id: str = "webhook-workers",
        tls: ssl.SSLContext | None = None,
    ) -> None:
        self._servers = bootstrap_servers
        self._topic = topic
        self._group_id = group_id
        self._tls = tls
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self) -> None:
        if self._consumer is None:
            consumer = AIOKafkaConsumer(
                self._topic,
                bootstrap_servers=self._servers,
                group_id=self._group_id,
                enable_auto_commit=False,
                auto_offset_reset="earliest",
                **_internal(self._tls),
            )
            try:
                await consumer.start()
            except BaseException:
                await consumer.stop()
                raise
            self._consumer = consumer

    async def poll(self, *, timeout_ms: int = 250, max_records: int = 50) -> list[tuple[str, str]]:
        await self.start()
        assert self._consumer is not None
        batch = await self._consumer.getmany(timeout_ms=timeout_ms, max_records=max_records)
        items: list[tuple[str, str]] = []
        for records in batch.values():
            for rec in records:
                doc = json.loads(rec.value)
                items.append((str(doc["tenant_id"]), str(doc["job_id"])))
        return items

    async def commit(self) -> None:
        if self._consumer is not None:
            await self._consumer.commit()

    async def close(self) -> None:
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None


class AiokafkaDestinationClient:
    """FR-DST-01: produces 1 Kafka record per message with Standard Webhooks headers."""

    def __init__(self, *, timeout: float = 15.0) -> None:
        self._timeout = timeout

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
        began = time.monotonic()
        security = "PLAINTEXT"
        if sasl_username and use_tls:
            security = "SASL_SSL"
        elif sasl_username:
            security = "SASL_PLAINTEXT"
        elif use_tls:
            security = "SSL"
        ssl_ctx = ssl.create_default_context() if use_tls else None
        producer = AIOKafkaProducer(
            bootstrap_servers=",".join(brokers),
            acks="all",
            security_protocol=security,
            sasl_mechanism="SCRAM-SHA-256" if sasl_username else "PLAIN",
            sasl_plain_username=sasl_username,
            sasl_plain_password=sasl_password,
            ssl_context=ssl_ctx,
            request_timeout_ms=int(self._timeout * 1000),
        )
        try:
            async with asyncio.timeout(self._timeout):
                await producer.start()
                try:
                    kafka_headers = [(k, v.encode("utf-8")) for k, v in headers.items()]
                    await producer.send_and_wait(topic, value=value, key=key, headers=kafka_headers)
                finally:
                    await producer.stop()
        except (KafkaTimeoutError, TimeoutError):
            return Outcome(_ms(began), ErrorClass.TIMEOUT)
        except (KafkaError, ssl.SSLError, OSError) as err:
            cls = ErrorClass.TLS if isinstance(err, ssl.SSLError) else ErrorClass.CONNECT
            return Outcome(_ms(began), cls)
        return Outcome(_ms(began), None, status_code=200)


def _ms(began: float) -> int:
    return round((time.monotonic() - began) * 1000)
