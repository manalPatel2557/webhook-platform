"""Worker process entry point and composition root (design C.1, C.7.5).

    python -m webhooks.worker.main

Reads WEBHOOK_WORKER_DATABASE_URL, WEBHOOK_MASTER_KEY_FILE and WEBHOOK_DEV_MODE,
WEBHOOK_RETRY_CLASSES_FILE (default config/retry_classes.toml), WEBHOOK_RETENTION_DAYS
(1-90, default 30, DR-08), WEBHOOK_WORKER_HEALTH_PORT (default 8001, FR-OPS-03),
WEBHOOK_WORKER_METRICS_PORT (default 9100, FR-OPS-04), WEBHOOK_SMTP_* (FR-END-06) and the
key provider settings (WEBHOOK_KEY_PROVIDER, FR-SEC-06).
SIGTERM or SIGINT stops claiming and lets sends in flight finish (NFR-REL-04).
"""

import asyncio
import contextlib
import logging
import os
import signal
import socket
from collections.abc import Awaitable, Callable
from pathlib import Path

from webhooks.core import config
from webhooks.core.clock import SystemClock
from webhooks.core.logging import configure
from webhooks.db.session import SqlUnitOfWork, pooled_engine
from webhooks.domain.retry_classes import parse_retry_class_table
from webhooks.integrations.kafka_client import (
    AiokafkaDestinationClient,
    AiokafkaJobConsumer,
    AiokafkaQueueBroker,
)
from webhooks.integrations.mailer import SmtpMailer
from webhooks.observability.metrics import PrometheusDeliveryMetrics, serve_worker_metrics
from webhooks.observability.tracing import tracer_from_env
from webhooks.security import key_provider
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.http_transport import EgressResolver, PinnedTransport
from webhooks.security.mtls import client_ssl_from_env
from webhooks.security.s3_client import HttpxObjectStorage
from webhooks.security.signing import signature_header
from webhooks.security.ssrf import SsrfGuard, system_resolver
from webhooks.services.chores import ChoreService
from webhooks.services.delivery import DeliveryService
from webhooks.services.health import HealthService
from webhooks.services.maintenance import ArchiveConfig, MaintenanceService
from webhooks.services.outbox import OutboxRelay
from webhooks.worker.dispatcher import Dispatcher, send
from webhooks.worker.health import serve

log = logging.getLogger(__name__)
MAINTAIN_EVERY = 3600.0  # seconds; idempotency records are purged hourly (C.5.8)
QUEUE_STATS_EVERY = 15.0  # seconds between queue-depth and breaker gauges (NFR-OBS-01)
CHORES_EVERY = 5.0  # seconds between bulk-replay pages and notice sends (FR-LOG-04, FR-END-06)


async def maintain(service: MaintenanceService, stop: asyncio.Event) -> None:
    """One housekeeping pass now and then every hour, until stopped (C.5.8, DB-17)."""
    while not stop.is_set():
        try:
            await service.run_once()
        except Exception:  # the database may be down; try again next hour
            log.exception("Maintenance pass failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), MAINTAIN_EVERY)


async def every(
    seconds: float, job: Callable[[], Awaitable[object]], name: str, stop: asyncio.Event
) -> None:
    while not stop.is_set():
        try:
            await job()
        except Exception:
            log.exception("%s failed", name)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), seconds)


async def run() -> None:
    config.check(["WEBHOOK_WORKER_DATABASE_URL", *config.key_settings()])  # FR-OPS-06
    table_file = os.environ.get("WEBHOOK_RETRY_CLASSES_FILE", "config/retry_classes.toml")
    table = parse_retry_class_table(Path(table_file).read_text())
    # fails closed: no key file, no start (NFR-SEC-06)
    cipher = EnvelopeCipher(key_provider.from_env())
    retention_days = int(os.environ.get("WEBHOOK_RETENTION_DAYS", "30"))
    internal_ssl = client_ssl_from_env()
    # jit off: the claim query's estimated cost crosses jit_above_cost, and compiling it took
    # ~1.7 s per claim while its endpoints stayed locked (benchmarks.md run 5)
    connect_args: dict[str, object] = {"server_settings": {"jit": "off"}}
    if internal_ssl is not None:
        connect_args["ssl"] = internal_ssl
    engine = pooled_engine(os.environ["WEBHOOK_WORKER_DATABASE_URL"], connect_args)
    uow = SqlUnitOfWork(engine)
    egress_url = os.environ.get("WEBHOOK_EGRESS_PROXY_URL", "").strip() or None
    if os.environ.get("WEBHOOK_REQUIRE_EGRESS_PROXY", "false") == "true" and egress_url is None:
        raise RuntimeError("WEBHOOK_EGRESS_PROXY_URL is required when egress proxy is enforced.")
    guard = SsrfGuard(
        allow_http=os.environ.get("WEBHOOK_DEV_MODE", "false") == "true",
        resolve=EgressResolver(egress_url, internal_ssl) if egress_url else system_resolver,
    )
    s3 = HttpxObjectStorage(egress_proxy_url=egress_url, egress_ssl=internal_ssl)
    archive = ArchiveConfig.from_env()
    archive_s3, archive_guard = s3, guard
    if archive is not None and archive.allow_private:
        # the operator's own store, on this network: reached directly, tenants' URLs never are
        archive_s3 = HttpxObjectStorage(verify=internal_ssl)
        archive_guard = SsrfGuard(allow_http=True, allow_private=True)
    maintenance = MaintenanceService(
        uow,
        retention_days,
        cipher=cipher,
        storage=archive_s3,
        guard=archive_guard,
        archive=archive,
    )
    tracer = tracer_from_env("webhook-worker")
    kafka_client = (  # opt-in only: see EndpointService(allow_kafka=...)
        AiokafkaDestinationClient()
        if os.environ.get("WEBHOOK_KAFKA_DESTINATIONS", "false") == "true"
        else None
    )
    service = DeliveryService(
        uow,
        f"{socket.gethostname()}:{os.getpid()}",
        table,
        cipher=cipher,
        guard=guard,
        transport=PinnedTransport(egress_proxy_url=egress_url, egress_ssl=internal_ssl),
        sign=signature_header,
        clock=SystemClock(),
        metrics=PrometheusDeliveryMetrics(),
        tracer=tracer,
        s3=s3,
        kafka=kafka_client,
    )
    serve_worker_metrics(int(os.environ.get("WEBHOOK_WORKER_METRICS_PORT", "9100")))
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    port = int(os.environ.get("WEBHOOK_WORKER_HEALTH_PORT", "8001"))
    server = await serve(HealthService(uow, cipher), port)
    queue_backend = os.environ.get("WEBHOOK_QUEUE_BACKEND", "postgres")
    kafka_brokers = os.environ.get("WEBHOOK_KAFKA_BROKERS", "kafka:29092")
    broker = (
        AiokafkaQueueBroker(kafka_brokers, tls=internal_ssl) if queue_backend == "kafka" else None
    )
    consumer = (
        AiokafkaJobConsumer(kafka_brokers, tls=internal_ssl) if queue_backend == "kafka" else None
    )
    try:
        tasks = [
            Dispatcher(service).run(stop),
            maintain(maintenance, stop),
            every(
                CHORES_EVERY,
                ChoreService(uow, SmtpMailer.from_env(), cipher).run_once,
                "Chores",
                stop,
            ),
            every(QUEUE_STATS_EVERY, service.report_queue, "Queue stats", stop),
        ]
        if broker is not None and consumer is not None:
            tasks.append(every(0.5, OutboxRelay(uow, broker).run_once, "Outbox relay", stop))
            tasks.append(_consume_kafka(service, consumer, stop))
        await asyncio.gather(*tasks)
    finally:
        if broker is not None:
            await broker.close()
        if consumer is not None:
            await consumer.close()
        if hasattr(tracer, "shutdown"):
            tracer.shutdown()
        server.close()
        await engine.dispose()


async def _consume_kafka(
    service: DeliveryService, consumer: AiokafkaJobConsumer, stop: asyncio.Event
) -> None:
    """NFR-SCAL-02: claim Kafka-queued jobs through PostgreSQL fencing tokens.

    A pointer is only a wake-up: a job that cannot be claimed now (endpoint limit, ordering, a
    retry later) is found by the Dispatcher's poll, so the batch is committed either way.
    """

    async def one(tenant_id: str, job_id: str) -> None:
        try:
            lease = await service.claim_job(tenant_id, job_id)
        except Exception:
            log.exception("Kafka claim failed", extra={"job_id": job_id})
            return
        if lease is not None:
            await send(service, lease)

    while not stop.is_set():
        try:
            batch = await consumer.poll()
            if batch:
                await asyncio.gather(*(one(tenant_id, job_id) for tenant_id, job_id in batch))
                await consumer.commit()
        except Exception:  # the broker is away: the Dispatcher delivers from PostgreSQL meanwhile
            log.exception("Kafka consumer pass failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), 1.0)


def main() -> None:
    configure()  # JSON lines with IDs and redaction (NFR-OBS-02, FR-OPS-07)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # logs full URLs at INFO (FR-OPS-07)
    asyncio.run(run())


if __name__ == "__main__":
    main()
