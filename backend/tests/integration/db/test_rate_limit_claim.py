"""Per-endpoint rate limit inside the claim (FR-END-04); a lease carries its body size
(FR-DEL-10)."""

import asyncpg

from webhooks.db.session import SqlUnitOfWork

from .conftest import Shop, _endpoint, _worker


async def test_a_rate_limit_caps_what_one_second_may_claim(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 12)
    await owner.execute("UPDATE endpoints SET rate_limit = 3 WHERE id = $1", endpoint)
    w = _worker(uow)
    leases = await w.claim(shop.tenant)
    assert len(leases) == 3
    assert {lease.size for lease in leases} == {2}  # the shop message body is 2 bytes
    assert await w.claim(shop.tenant) == []  # the same second: no budget left


async def test_rate_limit_combines_with_max_in_flight(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 10)
    await owner.execute(
        "UPDATE endpoints SET rate_limit = 5, max_in_flight = 2 WHERE id = $1", endpoint
    )
    w = _worker(uow)
    assert len(await w.claim(shop.tenant)) == 2  # capped by max_in_flight
    assert await w.claim(shop.tenant) == []  # 2 already in flight >= max_in_flight
