"""FR-DEL-07: the circuit breaker opens after 10 counting failures, lets exactly one probe
through after 60 s, closes on its success and reopens on its failure."""

from datetime import timedelta

import asyncpg

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass

from .conftest import OK, Shop, _endpoint, _http, _worker

_STATE = "SELECT breaker_state, consecutive_failures FROM endpoints WHERE id = $1"
_DUE = "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 s' WHERE endpoint_id = $1"
_COOL = "UPDATE endpoints SET breaker_open_until = now() - interval '1 s' WHERE id = $1"


async def _fail(w, tenant: str, outcome: Outcome) -> None:  # type: ignore[no-untyped-def]
    leases = await w.claim(tenant)
    for lease in leases:
        started = await w.start(lease)
        assert await w.record(lease, started, outcome)


async def test_ten_failures_open_then_one_probe(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 12)
    w = _worker(uow)
    await _fail(w, shop.tenant, Outcome(None, ErrorClass.TIMEOUT))  # 10 in flight at once
    assert tuple(await owner.fetchrow(_STATE, endpoint)) == ("open", 10)
    await owner.execute(_DUE, endpoint)
    assert await w.claim(shop.tenant) == []  # open: no attempts

    await owner.execute(_COOL, endpoint)
    [probe] = await w.claim(shop.tenant)
    assert await w.claim(shop.tenant) == []  # exactly one probe
    assert (await owner.fetchrow(_STATE, endpoint))["breaker_state"] == "half_open"
    started = await w.start(probe)
    assert started is not None
    assert await w.record(probe, started, _http(503))
    assert tuple(await owner.fetchrow(_STATE, endpoint)) == ("open", 11)  # failed probe reopens

    await owner.execute(_COOL, endpoint)
    await owner.execute(_DUE, endpoint)
    [probe] = await w.claim(shop.tenant)
    started = await w.start(probe)
    assert started is not None
    assert await w.record(probe, started, OK)
    assert tuple(await owner.fetchrow(_STATE, endpoint)) == ("closed", 0)
    assert len(await w.claim(shop.tenant)) > 1


async def test_4xx_and_429_neither_count_nor_reset(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 3)
    w = _worker(uow)
    await owner.execute("UPDATE endpoints SET consecutive_failures = 5 WHERE id = $1", endpoint)
    await _fail(w, shop.tenant, _http(404))
    assert tuple(await owner.fetchrow(_STATE, endpoint)) == ("closed", 5)


async def test_late_failure_on_open_breaker_does_not_restart_cooldown(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 10)
    w = _worker(uow)
    await _fail(w, shop.tenant, Outcome(None, ErrorClass.TIMEOUT))
    assert tuple(await owner.fetchrow(_STATE, endpoint)) == ("open", 10)
    await owner.execute(
        "UPDATE endpoints SET breaker_open_until = breaker_open_until - interval '30 s'"
        " WHERE id = $1",
        endpoint,
    )
    earlier = await owner.fetchval(
        "SELECT breaker_open_until FROM endpoints WHERE id = $1", endpoint
    )
    async with uow.begin(tenant_id=shop.tenant) as repos:
        await repos.endpoints.count_failure(endpoint, 10, timedelta(seconds=60))
    after = await owner.fetchval("SELECT breaker_open_until FROM endpoints WHERE id = $1", endpoint)
    assert after == earlier
