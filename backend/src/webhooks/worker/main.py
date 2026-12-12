"""Worker process entry point and composition root (design C.1, C.7.5).

    python -m webhooks.worker.main

Reads WEBHOOK_WORKER_DATABASE_URL, WEBHOOK_MASTER_KEY_FILE and WEBHOOK_DEV_MODE,
WEBHOOK_RETRY_CLASSES_FILE (default config/retry_classes.toml), WEBHOOK_RETENTION_DAYS
(1-90, default 30, DR-08) and WEBHOOK_WORKER_HEALTH_PORT (default 8001, FR-OPS-03).
SIGTERM or SIGINT stops claiming and lets sends in flight finish (NFR-REL-04).
"""

import asyncio
import contextlib
import logging
import os
import signal
import socket
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.core.logging import configure
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.retry_classes import parse_retry_class_table
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.http_transport import PinnedTransport
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.security.ssrf import SsrfGuard
from webhooks.services.delivery import DeliveryService
from webhooks.services.health import HealthService
from webhooks.services.maintenance import MaintenanceService
from webhooks.worker.dispatcher import Dispatcher
from webhooks.worker.health import serve

log = logging.getLogger(__name__)
MAINTAIN_EVERY = 3600.0  # seconds; idempotency records are purged hourly (C.5.8)


async def maintain(service: MaintenanceService, stop: asyncio.Event) -> None:
    """One housekeeping pass now and then every hour, until stopped (C.5.8, DB-17)."""
    while not stop.is_set():
        try:
            await service.run_once()
        except Exception:  # the database may be down; try again next hour
            log.exception("Maintenance pass failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), MAINTAIN_EVERY)


async def run() -> None:
    table_file = os.environ.get("WEBHOOK_RETRY_CLASSES_FILE", "config/retry_classes.toml")
    table = parse_retry_class_table(Path(table_file).read_text())
    # fails closed: no key file, no start (NFR-SEC-06)
    cipher = EnvelopeCipher(LocalKeyProvider.from_file(os.environ["WEBHOOK_MASTER_KEY_FILE"]))
    retention_days = int(os.environ.get("WEBHOOK_RETENTION_DAYS", "30"))
    engine = create_async_engine(os.environ["WEBHOOK_WORKER_DATABASE_URL"])
    uow = SqlUnitOfWork(engine)
    maintenance = MaintenanceService(uow, retention_days)
    service = DeliveryService(
        uow,
        f"{socket.gethostname()}:{os.getpid()}",
        table,
        cipher=cipher,
        guard=SsrfGuard(allow_http=os.environ.get("WEBHOOK_DEV_MODE", "false") == "true"),
        transport=PinnedTransport(),
        sign=signature_header,
        clock=SystemClock(),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    port = int(os.environ.get("WEBHOOK_WORKER_HEALTH_PORT", "8001"))
    server = await serve(HealthService(uow, cipher), port)
    try:
        await asyncio.gather(Dispatcher(service).run(stop), maintain(maintenance, stop))
    finally:
        server.close()
        await engine.dispose()


def main() -> None:
    configure()  # JSON lines with IDs and redaction (NFR-OBS-02, FR-OPS-07)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # logs full URLs at INFO (FR-OPS-07)
    asyncio.run(run())


if __name__ == "__main__":
    main()
