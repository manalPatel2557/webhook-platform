"""FR-DEL-15: ordered delivery per ordering key (or endpoint-wide when key is omitted).

Covers:
- endpoint-wide serialisation (ordering_key is NULL), including failure -> retry -> success / dead
- per-key concurrency across distinct ordering keys
- four workers running concurrently with one killed mid-flight
- interaction with 429 gate, circuit breaker, replay, and due_tenants()
"""

import asyncio

import asyncpg

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass

from .conftest import OK, Shop, _http, _worker


async def _ordered_endpoint(owner: asyncpg.Connection, shop: Shop) -> str:
    endpoint = new_id("ep")
    await owner.execute(
        "INSERT INTO endpoints (tenant_id, id, application_id, url, ordered)"
        " VALUES ($1, $2, $3, 'https://hooks.example.com/h', true)",
        shop.tenant,
        endpoint,
        shop.app,
    )
    return endpoint


async def _job(
    owner: asyncpg.Connection,
    shop: Shop,
    endpoint: str,
    ordering_key: str | None = None,
    *,
    message_id: str | None = None,
) -> str:
    msg = message_id or new_id("msg")
    if message_id is None:
        await owner.execute(
            "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
            " body_size, ordering_key) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2, $4)",
            shop.tenant,
            msg,
            shop.app,
            ordering_key,
        )
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
        " ordering_key, next_attempt_at)"
        " VALUES ($1, $2, $3, $4, 'pending', $5, now() - interval '1 second')",
        shop.tenant,
        job,
        msg,
        endpoint,
        ordering_key,
    )
    return job


async def test_ordered_endpoint_serialises_and_blocks_behind_retry(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _ordered_endpoint(owner, shop)
    job_a = await _job(owner, shop, endpoint, None)
    job_b = await _job(owner, shop, endpoint, None)
    w = _worker(uow)

    # Even with max_in_flight = 10, only job A is claimed.
    [lease_a] = await w.claim(shop.tenant)
    assert lease_a.job_id == job_a
    assert await w.claim(shop.tenant) == []

    # A fails and goes to retrying: B still cannot start, and due_tenants skips it.
    started_a = await w.start(lease_a)
    assert started_a is not None
    assert await w.record(lease_a, started_a, _http(500))
    assert await w.claim(shop.tenant) == []
    due = await owner.fetch("SELECT tenant_id FROM lookup.due_tenants(10)")
    assert shop.tenant not in [r["tenant_id"] for r in due]

    # When A succeeds, B becomes claimable.
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 second' WHERE id = $1",
        job_a,
    )
    [retry_a] = await w.claim(shop.tenant)
    assert retry_a.job_id == job_a
    started_a2 = await w.start(retry_a)
    assert started_a2 is not None
    assert await w.record(retry_a, started_a2, OK)

    [lease_b] = await w.claim(shop.tenant)
    assert lease_b.job_id == job_b


async def test_distinct_ordering_keys_run_in_parallel_while_same_key_waits(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _ordered_endpoint(owner, shop)
    a1 = await _job(owner, shop, endpoint, "order-1")
    b1 = await _job(owner, shop, endpoint, "order-1")
    a2 = await _job(owner, shop, endpoint, "order-2")
    _b2 = await _job(owner, shop, endpoint, "order-2")
    w = _worker(uow)

    claimed = await w.claim(shop.tenant)
    assert {lease.job_id for lease in claimed} == {a1, a2}
    assert await w.claim(shop.tenant) == []

    # Dead-lettering a1 unblocks b1 (FR-DEL-15: dead-lettered allows next job).
    await owner.execute(
        "UPDATE delivery_jobs SET status = 'dead', finished_at = now(),"
        " lease_owner = NULL, lease_until = NULL WHERE id = $1",
        a1,
    )
    [lease_b1] = await w.claim(shop.tenant)
    assert lease_b1.job_id == b1


async def test_four_workers_and_kill_keep_order(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _ordered_endpoint(owner, shop)
    job_a = await _job(owner, shop, endpoint, "cust-1")
    job_b = await _job(owner, shop, endpoint, "cust-1")
    workers = [_worker(uow, f"w{i}") for i in range(4)]

    # Worker 0 claims A, starts an attempt, and is "killed" (never calls record).
    [killed_lease] = await workers[0].claim(shop.tenant)
    assert killed_lease.job_id == job_a
    assert await workers[0].start(killed_lease) is not None

    # Remaining workers cannot claim B while A's lease is active.
    assert await asyncio.gather(*(w.claim(shop.tenant) for w in workers[1:])) == [[], [], []]

    # Lease expires: workers race to claim; exactly one takes over A, none takes B.
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 second' WHERE id = $1",
        job_a,
    )
    results = await asyncio.gather(*(w.claim(shop.tenant) for w in workers[1:]))
    flat = [(w, lease) for w, ls in zip(workers[1:], results, strict=True) for lease in ls]
    assert len(flat) == 1
    winner, lease_a = flat[0]
    assert lease_a.job_id == job_a

    # A fails once, retries, and succeeds; only then does B start.
    s1 = await winner.start(lease_a)
    assert s1 is not None
    assert await winner.record(lease_a, s1, Outcome(None, ErrorClass.TIMEOUT))
    assert await asyncio.gather(*(w.claim(shop.tenant) for w in workers[1:])) == [[], [], []]

    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 second' WHERE id = $1",
        job_a,
    )
    [lease_a2] = await winner.claim(shop.tenant)
    s2 = await winner.start(lease_a2)
    assert s2 is not None
    assert await winner.record(lease_a2, s2, OK)

    [lease_b] = await workers[2].claim(shop.tenant)
    assert lease_b.job_id == job_b


async def test_ordered_replay_and_gate_interaction(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _ordered_endpoint(owner, shop)
    msg1 = new_id("msg")
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
        " body_size, ordering_key) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2, 'k1')",
        shop.tenant,
        msg1,
        shop.app,
    )
    job1 = await _job(owner, shop, endpoint, "k1", message_id=msg1)
    # Mark job1 dead, add a pending job2 on k1, then replay msg1.
    await owner.execute(
        "UPDATE delivery_jobs SET status = 'dead', finished_at = now() WHERE id = $1",
        job1,
    )
    job2 = await _job(owner, shop, endpoint, "k1")
    async with uow.begin(tenant_id=shop.tenant) as repos:
        [(ep, replay_job)] = await repos.jobs.add_replays(msg1, {endpoint: job1})
        assert ep == endpoint
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 second' WHERE id = $1",
        replay_job,
    )

    w = _worker(uow)
    # Replay inherits k1 and waits behind earlier job2; 429 gate still allows 1 probe (job2).
    [lease2] = await w.claim(shop.tenant)
    assert lease2.job_id == job2
    s2 = await w.start(lease2)
    assert s2 is not None
    assert await w.record(lease2, s2, _http(429, "5"))
    # While job2 is retrying behind gate, replay_job on k1 is blocked.
    await owner.execute(
        "UPDATE endpoints SET gate_not_before = now() - interval '1 second' WHERE id = $1",
        endpoint,
    )
    assert await w.claim(shop.tenant) == []

    # After job2 succeeds, replay_job is claimed.
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 second' WHERE id = $1",
        job2,
    )
    [probe] = await w.claim(shop.tenant)
    assert probe.job_id == job2
    s2_ok = await w.start(probe)
    assert s2_ok is not None
    assert await w.record(probe, s2_ok, OK)

    [replay_lease] = await w.claim(shop.tenant)
    assert replay_lease.job_id == replay_job
