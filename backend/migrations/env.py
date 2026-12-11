"""Alembic entry point: runs migrations as the owner role (design C.5.4).

Migrations are plain SQL (`op.execute`), so there is no model metadata to compare against.
Each migration runs in one transaction: PostgreSQL DDL is transactional, so a failed
migration leaves nothing behind.
"""

import asyncio
import os

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine


def _migrate(connection: Connection) -> None:
    context.configure(connection=connection, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run() -> None:
    url = context.config.get_main_option("sqlalchemy.url")
    engine = create_async_engine(url or os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    async with engine.connect() as connection:
        await connection.run_sync(_migrate)
    await engine.dispose()


asyncio.run(_run())
