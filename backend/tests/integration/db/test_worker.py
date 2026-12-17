"""The worker loop end to end: PostgreSQL, the real pinned transport and the chaos receiver
(C.5.9, C.6.4; FR-DEL-01, FR-DEL-05, FR-DEL-14, NFR-REL-02, NFR-REL-04).

The URL check is faked to answer 127.0.0.1, because the real one rightly refuses it.
"""

import asyncio
from types import ModuleType
from typing import Any

import asyncpg
import pytest

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import format_secret
from webhooks.worker import dispatcher

from .conftest import (
    SECRET,
    Shop,
    _attempts,
    _dispatcher,
    _is,
    _job_to,
    _status,
    _true,
    _until,
    running,
)

pytestmark = pytest.mark.usefixtures("only_our_jobs")


async def test_delivers_a_signed_webhook(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHAOS_SECRET", format_secret(SECRET))
    job = await _job_to(owner, shop, chaos[1], "/ok?shop=1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _is(owner, job, "succeeded"))
    [request] = received
    assert (request["path"], request["webhook_id"], request["body"]) == (
        "/ok?shop=1",
        shop.message,
        "{}",
    )
    assert request["host"] == f"127.0.0.1:{chaos[1]}"
    assert request["signature_valid"] is True
    # CR-09: the attempt carries its job's endpoint, which route 31 lists by
    [attempt] = await _attempts(owner, job)
    endpoint = await owner.fetchval("SELECT endpoint_id FROM delivery_jobs WHERE id = $1", job)
    assert attempt["endpoint_id"] == endpoint
    assert attempt["response_headers_safe"] == '{"content-length":"0"}'


async def test_no_transaction_is_open_while_the_receiver_is_slow(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """FR-DEL-14 with a 2 s hold instead of 15 s: the property, not the duration, is tested."""
    job = await _job_to(owner, shop, chaos[1], "/slow/2")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
        await asyncio.sleep(0.2)
        # a transaction held across the request would be >= 0.2 s old; the loop's own short
        # polling transactions may be caught in flight and are not what FR-DEL-14 forbids
        open_transactions = await owner.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'webhook_worker'"
            " AND xact_start < clock_timestamp() - interval '150 ms'"
        )
        assert open_transactions == 0
        assert await _status(owner, job) == "in_flight"
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_the_lease_is_renewed_while_the_request_runs(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    job = await _job_to(owner, shop, chaos[1], "/slow/1.5")
    lease = "SELECT lease_until FROM delivery_jobs WHERE id = $1"
    async with running(_dispatcher(uow, renew_every=0.5)):
        await _until(lambda: _true(bool(received)))
        first = await owner.fetchval(lease, job)
        await asyncio.sleep(0.8)
        assert await owner.fetchval(lease, job) > first
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_stop_lets_the_send_in_flight_finish(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """NFR-REL-04: after SIGTERM nothing new is claimed and the send in flight is recorded."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "succeeded"


async def test_a_killed_worker_job_is_taken_over_with_the_same_webhook_id(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """C.6.4 "worker killed during the request", NFR-REL-02 and NFR-REL-05: a grace of 0 s
    cancels the send mid-request, as a crash would; its lease then runs out."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow, "dying", grace=0)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "in_flight"
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 s' WHERE id = $1", job
    )
    async with running(_dispatcher(uow, "rescuer")):
        await _until(lambda: _is(owner, job, "succeeded"))
    first, second = await _attempts(owner, job)
    assert (first["error_class"], first["worker_id"]) == ("lease_expired", "dying")
    assert (second["status_code"], second["worker_id"]) == (200, "rescuer")
    assert [r["webhook_id"] for r in received] == [shop.message, shop.message]


async def test_a_tenant_at_its_endpoint_cap_is_not_skipped(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-08 (C.7.8): 15 jobs to one endpoint, 10 in flight at a time. The 11th is claimed
    when a send finishes, not after the idle-tenant pause (set to 30 s here to make it show)."""
    monkeypatch.setattr(dispatcher, "SKIP", 30.0)
    job = await _job_to(owner, shop, chaos[1], "/slow/0.5")
    endpoint = await owner.fetchval("SELECT endpoint_id FROM delivery_jobs WHERE id = $1", job)
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " SELECT $1, id, $2, $3, 'pending' FROM unnest($4::text[]) AS id",
        shop.tenant,
        shop.message,
        endpoint,
        [new_id("job") for _ in range(14)],
    )
    succeeded = "SELECT count(*) FROM delivery_jobs WHERE endpoint_id = $1 AND status = 'succeeded'"
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(len(received) >= 10))
        await _until(lambda: _count_is(owner, succeeded, endpoint, 15), seconds=5)


async def _count_is(owner: asyncpg.Connection, sql: str, arg: str, count: int) -> bool:
    return bool(await owner.fetchval(sql, arg) == count)
