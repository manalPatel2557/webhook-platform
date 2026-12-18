"""NFR-PERF-05: no per-request connection setup."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from webhooks.db.session import pooled_engine

from ..conftest import _url


async def _backends(engine: AsyncEngine, transactions: int) -> set[int]:
    async def one() -> int:
        async with engine.begin() as conn:
            pid = await conn.scalar(text("SELECT pg_backend_pid() FROM pg_sleep(0.02)"))
            return int(pid or 0)

    return set(await asyncio.gather(*(one() for _ in range(transactions))))


async def test_a_burst_reuses_the_same_connections(database: None) -> None:
    engine = pooled_engine(_url("WORKER", "webhooks_test"), {})
    try:
        first = await _backends(engine, 40)
        assert len(first) <= 10
        assert await _backends(engine, 40) <= first  # none was closed and opened again
    finally:
        await engine.dispose()
