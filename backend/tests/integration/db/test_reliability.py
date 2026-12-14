"""Reliability gates under failure (C.11.2; NFR-REL-01, 02, 04, 05; C.6.4 T3; DB-06).

Workers are killed by cancelling their sends mid-request (grace 0 s), as a crash would; a
PostgreSQL restart is simulated by terminating every worker connection, which is what the
worker sees when the server goes away. Lease expiry is moved forward instead of waited for.
Already covered elsewhere: the fenced late write (test_queue.py, an expired lease is taken
over) and the API's 503 while the database is down (api/test_messages.py).
"""

import asyncio
import time
from collections import Counter
from types import ModuleType
from typing import Any

import asyncpg
import pytest

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import LEASE
from webhooks.worker.dispatcher import GRACE

from .conftest import Shop, _dispatcher, _job_to, _status, _true, _until, running

pytestmark = pytest.mark.usefixtures("only_our_jobs")

MESSAGES = 30


async def _accept(owner: asyncpg.Connection, shop: Shop, port: int) -> tuple[list[str], list[str]]:
    """MESSAGES accepted messages, each with one job to its own slow endpoint."""
    messages, jobs = [], []
    for _ in range(MESSAGES):
        one = Shop(shop.tenant, shop.app, new_id("msg"))
        await owner.execute(
            "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
            " VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
            one.tenant,
            one.message,
            one.app,
        )
        messages.append(one.message)
        jobs.append(await _job_to(owner, one, port, "/slow/0.2"))
    return messages, jobs


async def _drop_worker_connections(owner: asyncpg.Connection) -> int:
    dropped: int = await owner.fetchval(
        "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity"
        " WHERE usename = 'webhook_worker'"
    )
    return dropped


async def _all_succeeded(owner: asyncpg.Connection, jobs: list[str]) -> bool:
    done = await owner.fetchval(
        "SELECT count(*) FROM delivery_jobs WHERE id = ANY($1) AND status = 'succeeded'", jobs
    )
    return bool(done == len(jobs))


async def test_no_accepted_message_is_lost_when_workers_and_the_database_die(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """NFR-REL-01, NFR-REL-02, NFR-REL-05: two workers under load; one is killed and the
    database connections drop twice; every accepted message still arrives, duplicates
    included only with the original `webhook-id`."""
    messages, jobs = await _accept(owner, shop, chaos[1])
    async with running(_dispatcher(uow, "steady")):
        async with running(_dispatcher(uow, "dying", grace=0)):
            await _until(lambda: _true(len(received) >= 5))
            assert await _drop_worker_connections(owner) > 0  # under load: some were in use
            await _until(lambda: _true(len(received) >= 15))
        await _drop_worker_connections(owner)
        await asyncio.sleep(1)  # steady's sends finish; what is still in flight is orphaned
        # NFR-REL-05 bound: no lease runs past 60 s, so the next claim pass after it takes over
        assert await owner.fetchval(
            "SELECT coalesce(bool_and(lease_until <= now() + $2), true) FROM delivery_jobs"
            " WHERE id = ANY($1) AND status = 'in_flight'",
            jobs,
            LEASE,
        )
        await owner.execute(
            "UPDATE delivery_jobs SET lease_until = now() - interval '1 s'"
            " WHERE id = ANY($1) AND status = 'in_flight'",
            jobs,
        )
        await _until(lambda: _all_succeeded(owner, jobs), 30)
    sent = Counter(r["webhook_id"] for r in received)
    assert set(sent) == set(messages)  # nothing lost, nothing invented
    assert sum(sent.values()) >= MESSAGES
    assert not await owner.fetchval(
        "SELECT count(*) FROM delivery_attempts WHERE job_id = ANY($1) AND finished_at IS NULL",
        jobs,
    )


async def test_on_stop_a_send_past_the_grace_is_released_in_time(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """NFR-REL-04: after SIGTERM nothing new is claimed, and a send still running after the
    grace is cancelled, leaving its lease to expire for another worker (DB-06)."""
    assert GRACE < 30
    slow = await _job_to(owner, shop, chaos[1], "/slow/3")
    stop = asyncio.Event()
    task = asyncio.create_task(_dispatcher(uow, grace=0.5).run(stop))
    await _until(lambda: _true(bool(received)))
    stop.set()
    stopped = time.monotonic()
    later = await _job_to(owner, Shop(shop.tenant, shop.app, shop.message), chaos[1], "/ok")
    await asyncio.wait_for(task, 5)
    assert time.monotonic() - stopped < 1.5
    assert await _status(owner, slow) == "in_flight"
    assert await _status(owner, later) == "pending"
