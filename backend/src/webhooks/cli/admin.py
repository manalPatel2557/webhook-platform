"""Operator commands, run as the owner role (design C.1, DB-19).

    python -m webhooks.cli.admin maintain-partitions

Reads WEBHOOK_OWNER_DATABASE_URL and WEBHOOK_RETENTION_DAYS (1-90, default 30, DR-08).
Safe to run any number of times: a second run changes nothing.
"""

import argparse
import asyncio
import os

from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.db.repositories.partitions import maintain_attempt_partitions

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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m webhooks.cli.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("maintain-partitions", help="create and drop delivery_attempts partitions")
    parser.parse_args(argv)
    asyncio.run(_maintain_partitions())


if __name__ == "__main__":
    main()
