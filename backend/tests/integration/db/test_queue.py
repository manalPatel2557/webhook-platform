"""The worker's queue on real PostgreSQL as webhook_worker (C.5.6, C.5.9, C.6.4; FR-DEL-05, DB-05,
DB-13, DB-15). The M5 exit tests that need no HTTP: claim, takeover, settle, gate, RECORD retries.

Times are the database's, so tests move them by updating rows as the owner.
"""

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
import pytest

from webhooks.core.errors import (
    TransientDatabaseError,
    UrlNotAllowedError,
)
from webhooks.core.ids import new_id
from webhooks.db.session import SqlRepositories, SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.services.delivery import DeliveryService

from .conftest import (
    BACKEND,
    OK,
    SECRET,
    DownCipher,
    FakeGuard,
    FakeTransport,
    Shop,
    _attempts,
    _endpoint,
    _http,
    _job,
    _signed_endpoint,
    _worker,
)


async def test_claim_start_record_success(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 1)
    w = _worker(uow)
    assert shop.tenant in await w.due_tenants(1000)
    [lease] = await w.claim(shop.tenant)
    assert (lease.endpoint_id, lease.token, lease.attempt_count) == (endpoint, 1, 0)
    started = await w.start(lease)
    assert started is not None
    assert started.attempt_number == 1
    assert await w.renew(lease)
    assert await w.record(lease, started, OK)

    job = await _job(owner, lease.job_id)
    assert (job["status"], job["attempt_count"], job["lease_owner"]) == ("succeeded", 1, None)
    assert job["finished_at"] is not None
    [attempt] = await _attempts(owner, lease.job_id)
    assert (attempt["status_code"], attempt["error_class"]) == (200, None)
    assert attempt["finished_at"] is not None
    assert await owner.fetchval("SELECT last_success_at FROM endpoints WHERE id = $1", endpoint)
    assert await w.claim(shop.tenant) == []


async def test_a_failure_waits_its_retry_delay(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _endpoint(owner, shop, 1)
    w = _worker(uow)
    [lease] = await w.claim(shop.tenant)
    started = await w.start(lease)
    assert started is not None
    assert await w.record(lease, started, _http(503))
    job = await _job(owner, lease.job_id)
    assert (job["status"], job["retry_class"], job["last_error_class"]) == (
        "retrying",
        "long",
        "http",
    )
    wait = await owner.fetchval(
        "SELECT next_attempt_at - now() FROM delivery_jobs WHERE id = $1", lease.job_id
    )
    assert 4 < wait.total_seconds() <= 5
    assert await w.claim(shop.tenant) == []  # not due for 5 s


async def test_concurrent_claims_are_disjoint_and_respect_the_limit(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 100)
    workers = [_worker(uow, f"w{i}") for i in range(4)]
    for _ in range(3):
        claims = await asyncio.gather(
            *(w.claim(shop.tenant, per_endpoint_cap=100) for w in workers)
        )
        ids = [lease.job_id for leases in claims for lease in leases]
        assert len(ids) == len(set(ids))  # disjoint
    live = await owner.fetchval(
        "SELECT count(*) FROM delivery_jobs WHERE endpoint_id = $1 AND status = 'in_flight'",
        endpoint,
    )
    assert live == 10  # max_in_flight (DB-13)


async def test_four_workers_one_endpoint_no_deadlock(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    """1,000 rounds of CLAIM, ATTEMPT START and RECORD in total (DB-15)."""
    endpoint = await _endpoint(owner, shop, 1000)

    async def run(w: DeliveryService) -> int:
        recorded = 0
        for round_ in range(250):  # a claim may come back empty while another worker holds it
            for lease in await w.claim(shop.tenant, per_endpoint_cap=1):
                started = await w.start(lease)
                assert started is not None
                outcome = _http(500) if round_ % 7 == 0 else OK
                assert await w.record(lease, started, outcome)  # a deadlock would raise
                recorded += 1
        return recorded

    recorded = await asyncio.gather(*(run(_worker(uow, f"w{i}")) for i in range(4)))
    assert sum(1 for r in recorded if r) >= 2  # the workers really ran side by side
    statuses = await owner.fetch(
        "SELECT status, count(*) FROM delivery_jobs WHERE endpoint_id = $1 GROUP BY status",
        endpoint,
    )
    # every claim was recorded; some jobs may still wait their turn
    assert {r["status"] for r in statuses} <= {"succeeded", "retrying", "pending"}
    broken = await owner.fetchval(  # 6.3: at most one open attempt, no repeated number
        "SELECT count(*) FROM (SELECT job_id FROM delivery_attempts a"
        " JOIN delivery_jobs j ON j.id = a.job_id WHERE j.endpoint_id = $1"
        " GROUP BY job_id HAVING count(*) FILTER (WHERE a.finished_at IS NULL) > 1"
        " OR count(*) <> count(DISTINCT attempt_number)) x",
        endpoint,
    )
    assert broken == 0


async def test_rotation_reaches_a_small_endpoint(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    """DB-13 with 200 jobs each instead of 10,000: the order, not the volume, is under test."""
    await _endpoint(owner, shop, 200)
    await _endpoint(owner, shop, 200)
    small = await _endpoint(owner, shop, 5)
    w = _worker(uow)
    first = {lease.endpoint_id for lease in await w.claim(shop.tenant, max_endpoints=2)}
    second = {lease.endpoint_id for lease in await w.claim(shop.tenant, max_endpoints=2)}
    assert small not in first
    assert small in second


async def test_429_pauses_then_one_probe_reopens(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 5)
    w = _worker(uow)
    leases = await w.claim(shop.tenant)
    starts = [await w.start(lease) for lease in leases]
    assert all(starts)
    assert await w.record(leases[0], starts[0], _http(429, "120"))  # type: ignore[arg-type]
    pause = await owner.fetchval(
        "SELECT gate_not_before - now() FROM endpoints WHERE id = $1", endpoint
    )
    assert 119 < pause.total_seconds() <= 120
    assert await w.record(leases[1], starts[1], OK)  # type: ignore[arg-type]
    for lease, started in zip(leases[2:], starts[2:], strict=True):
        assert await w.record(lease, started, _http(500))  # type: ignore[arg-type]
    gate = "SELECT gate_closed_at IS NOT NULL FROM endpoints WHERE id = $1"
    assert await owner.fetchval(gate, endpoint)  # an older success does not open it
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 s' WHERE endpoint_id = $1",
        endpoint,
    )
    assert await w.claim(shop.tenant) == []  # still paused

    await owner.execute(
        "UPDATE endpoints SET gate_not_before = now() - interval '1 s' WHERE id = $1", endpoint
    )
    [probe] = await w.claim(shop.tenant)  # one request while the gate is closed
    assert await w.claim(shop.tenant) == []
    probe_start = await w.start(probe)
    assert probe_start is not None
    assert await w.record(probe, probe_start, OK)
    assert not await owner.fetchval(gate, endpoint)
    assert len(await w.claim(shop.tenant)) == 3


async def test_a_probe_started_before_a_later_pause_does_not_reopen(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 2)
    await owner.execute(
        "UPDATE endpoints SET gate_closed_at = now(), gate_not_before = now() - interval '1 s'"
        " WHERE id = $1",
        endpoint,
    )
    w = _worker(uow)
    [probe] = await w.claim(shop.tenant)
    started = await w.start(probe)
    assert started is not None
    await owner.execute(  # an older request's 429 moved the pause later meanwhile
        "UPDATE endpoints SET gate_not_before = now() + interval '60 s' WHERE id = $1", endpoint
    )
    assert await w.record(probe, started, OK)
    assert await owner.fetchval(
        "SELECT gate_closed_at IS NOT NULL FROM endpoints WHERE id = $1", endpoint
    )


async def test_an_expired_lease_is_taken_over(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _endpoint(owner, shop, 1)
    slow, fast = _worker(uow, "slow"), _worker(uow, "fast")
    [old] = await slow.claim(shop.tenant)
    old_start = await slow.start(old)
    assert old_start is not None
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 s' WHERE id = $1", old.job_id
    )
    [new] = await fast.claim(shop.tenant)
    assert (new.job_id, new.token, new.attempt_count) == (old.job_id, 2, 1)
    assert not await slow.renew(old)
    assert not await slow.record(old, old_start, OK)  # discarded: a newer claim owns the job
    new_start = await fast.start(new)
    assert new_start is not None
    assert new_start.attempt_number == 2
    assert await fast.record(new, new_start, OK)
    first, second = await _attempts(owner, old.job_id)
    assert (first["error_class"], first["finished_at"] is not None) == ("lease_expired", True)
    assert second["status_code"] == 200
    assert (await _job(owner, old.job_id))["status"] == "succeeded"


@pytest.mark.parametrize(
    "outcome",
    [_http(500), _http(410), _http(429, "30"), OK],
    ids=["retry", "gone", "gate", "success"],
)
async def test_a_stale_lease_changes_nothing_whatever_its_outcome(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, outcome: Outcome
) -> None:
    # FR-DEL-05: every write after a claim is fenced, including the endpoint side effects
    # (breaker count, 429 gate, 410 disable) that a late result would otherwise cause
    endpoint = await _endpoint(owner, shop, 1)
    slow, fast = _worker(uow, "slow"), _worker(uow, "fast")
    [old] = await slow.claim(shop.tenant)
    old_start = await slow.start(old)
    assert old_start is not None
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 s' WHERE id = $1", old.job_id
    )
    [new] = await fast.claim(shop.tenant)
    assert await slow.start(old) is None
    assert not await slow.defer(old)
    endpoint_sql = "SELECT * FROM endpoints WHERE id = $1"  # every column, updated_at included
    endpoint_before = dict(await owner.fetchrow(endpoint_sql, endpoint))
    job_before = dict(await _job(owner, old.job_id))
    attempts_before = [dict(a) for a in await _attempts(owner, old.job_id)]

    assert not await slow.record(old, old_start, outcome)

    assert dict(await owner.fetchrow(endpoint_sql, endpoint)) == endpoint_before
    assert dict(await _job(owner, old.job_id)) == job_before
    assert [dict(a) for a in await _attempts(owner, old.job_id)] == attempts_before
    assert (job_before["status"], job_before["fencing_token"]) == ("in_flight", new.token)


@pytest.mark.parametrize(
    ("attempts", "enabled", "status", "reason"),
    [(10, True, "dead", None), (3, False, "cancelled", "endpoint_disabled")],
)
async def test_expired_leases_that_may_not_be_sent_again_are_settled(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    attempts: int,
    enabled: bool,
    status: str,
    reason: str | None,
) -> None:
    endpoint = await _endpoint(owner, shop, 1)
    job = await owner.fetchval("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
    await owner.execute(
        "UPDATE delivery_jobs SET status = 'in_flight', lease_owner = 'gone', fencing_token = 1,"
        " lease_until = now() - interval '1 s', attempt_count = $2 WHERE id = $1",
        job,
        attempts,
    )
    await owner.execute(
        "INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number,"
        " fencing_token, worker_id, started_at)"
        " VALUES ($1, $2, $3, $5, $4, 1, 'gone', now() - interval '2 min')",
        shop.tenant,
        new_id("att"),
        job,
        attempts,
        endpoint,
    )
    await owner.execute("UPDATE endpoints SET enabled = $2 WHERE id = $1", endpoint, enabled)
    assert shop.tenant in await _worker(uow).due_tenants(1000)
    assert await _worker(uow).claim(shop.tenant) == []
    row = await _job(owner, job)
    assert (row["status"], row["cancel_reason"], row["last_error_class"]) == (
        status,
        reason,
        "lease_expired",
    )
    [attempt] = await _attempts(owner, job)
    assert (attempt["error_class"], attempt["finished_at"] is not None) == ("lease_expired", True)


async def test_record_without_its_attempt_rolls_back(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _endpoint(owner, shop, 1)
    w = _worker(uow)
    [lease] = await w.claim(shop.tenant)
    started = await w.start(lease)
    assert started is not None
    await owner.execute("DELETE FROM delivery_attempts WHERE job_id = $1", lease.job_id)
    assert not await w.record(lease, started, OK)
    job = await _job(owner, lease.job_id)
    assert (job["status"], job["fencing_token"]) == ("in_flight", lease.token)  # waits for takeover


async def test_disabled_while_in_flight(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 3)
    w = _worker(uow)
    failing, passing = await w.claim(shop.tenant, per_endpoint_cap=2)
    s1, s2 = await w.start(failing), await w.start(passing)
    assert s1 is not None
    assert s2 is not None
    await owner.execute(
        "UPDATE endpoints SET enabled = false, disabled_reason = 'manual', disabled_at = now()"
        " WHERE id = $1",
        endpoint,
    )
    assert await w.record(failing, s1, Outcome(15_000, ErrorClass.TIMEOUT))
    assert await w.record(passing, s2, OK)
    assert [(await _job(owner, j.job_id))["status"] for j in (failing, passing)] == [
        "cancelled",
        "succeeded",
    ]
    assert (await _job(owner, failing.job_id))["cancel_reason"] == "endpoint_disabled"


async def test_410_disables_the_endpoint_and_cancels_its_waiting_jobs(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 3)
    w = _worker(uow)
    [lease] = await w.claim(shop.tenant, per_endpoint_cap=1)
    started = await w.start(lease)
    assert started is not None
    assert await w.record(lease, started, _http(410))
    row = await owner.fetchrow(
        "SELECT enabled, disabled_reason FROM endpoints WHERE id = $1", endpoint
    )
    assert (row["enabled"], row["disabled_reason"]) == (False, "gone")
    jobs = await owner.fetch(
        "SELECT id, status, cancel_reason FROM delivery_jobs WHERE endpoint_id = $1", endpoint
    )
    reasons = {j["id"]: (j["status"], j["cancel_reason"]) for j in jobs}
    assert reasons.pop(lease.job_id) == ("cancelled", "endpoint_gone")
    assert set(reasons.values()) == {("cancelled", "endpoint_disabled")}
    assert (
        await owner.fetchval(
            "SELECT count(*) FROM audit_events WHERE action = 'endpoint.disabled_by_410'"
            " AND target_id = $1 AND actor_type = 'system'",
            endpoint,
        )
        == 1
    )


@pytest.mark.parametrize(("attempts", "status"), [(0, "pending"), (2, "retrying")])
async def test_key_provider_down_defers_without_using_an_attempt(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, attempts: int, status: str
) -> None:
    endpoint = await _endpoint(owner, shop, 1)
    await owner.execute(
        "UPDATE delivery_jobs SET attempt_count = $2 WHERE endpoint_id = $1", endpoint, attempts
    )
    w = _worker(uow)
    [lease] = await w.claim(shop.tenant)
    assert await w.defer(lease)
    job = await _job(owner, lease.job_id)
    assert (job["status"], job["attempt_count"], job["lease_owner"]) == (status, attempts, None)
    assert not await w.defer(lease)  # fenced: the lease is gone


class Flaky:
    """A unit of work whose next transaction fails as a deadlock would, before or after its
    commit (C.5.6: the retry must record exactly one result either way)."""

    def __init__(self, uow: SqlUnitOfWork, after_commit: bool) -> None:
        self._uow = uow
        self._after_commit = after_commit
        self.armed = False

    @asynccontextmanager
    async def begin(
        self, *, tenant_id: str | None = None, user_id: str | None = None
    ) -> AsyncIterator[SqlRepositories]:
        async with self._uow.begin(tenant_id=tenant_id, user_id=user_id) as repos:
            yield repos
            if self.armed and not self._after_commit:
                self.armed = False
                raise TransientDatabaseError("forced deadlock")  # rolls this transaction back
        if self.armed:
            self.armed = False
            raise TransientDatabaseError("connection lost at commit")


@pytest.mark.parametrize("after_commit", [False, True])
async def test_record_is_retried_and_counts_once(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, after_commit: bool
) -> None:
    await _endpoint(owner, shop, 1)
    flaky = Flaky(uow, after_commit)
    w = _worker(flaky)
    [lease] = await w.claim(shop.tenant)
    started = await w.start(lease)
    assert started is not None
    flaky.armed = True
    assert await w.record(lease, started, OK)
    assert (await _job(owner, lease.job_id))["status"] == "succeeded"
    [attempt] = await _attempts(owner, lease.job_id)
    assert attempt["status_code"] == 200


async def test_a_tenant_behind_a_pause_is_not_due(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 1)
    await owner.execute(
        "UPDATE endpoints SET gate_closed_at = now(), gate_not_before = now() + interval '1 min'"
        " WHERE id = $1",
        endpoint,
    )
    assert shop.tenant not in await _worker(uow).due_tenants(1000)  # DB-04


def test_only_the_claim_sets_in_flight() -> None:
    """Only the JobQueue claims (C.5.6): `claim` and the Kafka path's fenced `claim_job`."""
    found = [
        (path.name, len(re.findall(r"SET\s+status\s*=\s*'in_flight'", path.read_text())))
        for path in (BACKEND / "src" / "webhooks" / "db").rglob("*.py")
    ]
    assert [f for f in found if f[1]] == [("jobs.py", 2)]


async def test_deliver_signs_and_sends_the_stored_bytes_to_the_checked_address(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _signed_endpoint(owner, shop)
    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [lease] = await w.claim(shop.tenant)
    assert await w.deliver(lease)

    [(url, address, headers, body)] = transport.sent
    assert (url, address, body) == ("https://hooks.example.com/h", "203.0.113.7", b"{}")
    assert headers["webhook-id"] == shop.message
    timestamp = int(headers["webhook-timestamp"])
    assert headers["webhook-signature"] == signature_header(
        shop.message, timestamp, b"{}", [SECRET]
    )
    assert headers["content-type"] == "application/json"
    assert headers["user-agent"] == "WebhookPlatform/1.0"
    assert transport.captured == [False]  # capture is off by default (FR-LOG-02)
    assert (await _job(owner, lease.job_id))["status"] == "succeeded"


@pytest.mark.parametrize(
    ("code", "error_class", "status"),
    [("private_address", "ssrf_blocked", "dead"), ("unresolvable", "dns", "retrying")],
)
async def test_a_url_refused_at_attempt_time_is_recorded_not_sent(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    code: str,
    error_class: str,
    status: str,
) -> None:
    await _signed_endpoint(owner, shop)
    refusal = UrlNotAllowedError("no", [{"field": "url", "code": code, "message": "no"}])
    transport = FakeTransport()
    w = _worker(uow, guard=FakeGuard(refusal), transport=transport)
    [lease] = await w.claim(shop.tenant)
    assert await w.deliver(lease)
    assert transport.sent == []
    [attempt] = await _attempts(owner, lease.job_id)
    assert (attempt["error_class"], attempt["latency_ms"]) == (error_class, None)
    assert (await _job(owner, lease.job_id))["status"] == status


async def test_deliver_defers_when_the_key_provider_is_down(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _signed_endpoint(owner, shop)
    transport = FakeTransport()
    w = _worker(uow, transport=transport, cipher=DownCipher(LocalKeyProvider(bytes(32))))
    [lease] = await w.claim(shop.tenant)
    assert not await w.deliver(lease)
    assert transport.sent == []
    assert await _attempts(owner, lease.job_id) == []
    job = await _job(owner, lease.job_id)
    assert (job["status"], job["attempt_count"]) == ("pending", 0)


async def test_deliver_with_a_lost_lease_sends_nothing(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _signed_endpoint(owner, shop)
    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [lease] = await w.claim(shop.tenant)
    await owner.execute("UPDATE delivery_jobs SET fencing_token = 99 WHERE id = $1", lease.job_id)
    assert not await w.deliver(lease)
    assert transport.sent == []


async def test_deliver_captures_only_when_the_tenant_turned_it_on(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _signed_endpoint(owner, shop)
    await owner.execute("UPDATE tenants SET response_capture = true WHERE id = $1", shop.tenant)
    transport = FakeTransport(Outcome(12, status_code=200, excerpt="thanks"))
    w = _worker(uow, transport=transport)
    [lease] = await w.claim(shop.tenant)
    assert await w.deliver(lease)
    assert transport.captured == [True]
    [attempt] = await _attempts(owner, lease.job_id)
    assert attempt["response_excerpt"] == "thanks"
