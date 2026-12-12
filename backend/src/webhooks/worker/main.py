"""Worker process entry point and composition root (design C.1, C.7.5).

    python -m webhooks.worker.main

Reads WEBHOOK_WORKER_DATABASE_URL, WEBHOOK_MASTER_KEY_FILE and WEBHOOK_DEV_MODE, and
WEBHOOK_RETRY_CLASSES_FILE (default config/retry_classes.toml). SIGTERM or SIGINT stops
claiming and lets sends in flight finish (NFR-REL-04).
"""

import asyncio
import logging
import os
import signal
import socket
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.retry_classes import parse_retry_class_table
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.http_transport import PinnedTransport
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.security.ssrf import SsrfGuard
from webhooks.services.delivery import DeliveryService
from webhooks.worker.dispatcher import Dispatcher


async def run() -> None:
    table_file = os.environ.get("WEBHOOK_RETRY_CLASSES_FILE", "config/retry_classes.toml")
    table = parse_retry_class_table(Path(table_file).read_text())
    # fails closed: no key file, no start (NFR-SEC-06)
    cipher = EnvelopeCipher(LocalKeyProvider.from_file(os.environ["WEBHOOK_MASTER_KEY_FILE"]))
    engine = create_async_engine(os.environ["WEBHOOK_WORKER_DATABASE_URL"])
    service = DeliveryService(
        SqlUnitOfWork(engine),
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
    try:
        await Dispatcher(service).run(stop)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # logs full URLs at INFO (FR-OPS-07)
    asyncio.run(run())


if __name__ == "__main__":
    main()
