"""Operator commands, run as the owner role (design C.1, DB-19).

    python -m webhooks.cli.admin maintain-partitions
    python -m webhooks.cli.admin check-secrets

Read WEBHOOK_OWNER_DATABASE_URL; maintain-partitions also WEBHOOK_RETENTION_DAYS (1-90,
default 30, DR-08) and is safe to run any number of times. check-secrets (the restore test,
DR-11, DR-14) also reads WEBHOOK_MASTER_KEY_FILE and exits 1 unless at least one secret
opens and none fails.
"""

import argparse
import asyncio
import os
import sys

from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.db.repositories.partitions import maintain_attempt_partitions
from webhooks.db.session import SqlUnitOfWork
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.services.restore_check import RestoreCheckService

DAYS_AHEAD = 7  # DB-19


async def _maintain_partitions() -> None:
    retention_days = int(os.environ.get("WEBHOOK_RETENTION_DAYS", "30"))
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        async with engine.begin() as conn:  # one transaction: all changes or none
            changes = await maintain_attempt_partitions(
                conn, SystemClock().now().date(), DAYS_AHEAD, retention_days
            )
    finally:
        await engine.dispose()
    for action, partition in changes:
        print(action, partition)


async def _check_secrets() -> int:
    cipher = EnvelopeCipher(LocalKeyProvider.from_file(os.environ["WEBHOOK_MASTER_KEY_FILE"]))
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        opened, failed = await RestoreCheckService(SqlUnitOfWork(engine), cipher).run()
    finally:
        await engine.dispose()
    for name in failed:
        print("cannot open secret", name)
    print(f"secrets opened: {opened}, failed: {len(failed)}")
    return 0 if opened and not failed else 1  # no secret at all proves nothing


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m webhooks.cli.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("maintain-partitions", help="create and drop delivery_attempts partitions")
    commands.add_parser("check-secrets", help="restore test: open every secret with the master key")
    if parser.parse_args(argv).command == "check-secrets":
        sys.exit(asyncio.run(_check_secrets()))
    asyncio.run(_maintain_partitions())


if __name__ == "__main__":
    main()
