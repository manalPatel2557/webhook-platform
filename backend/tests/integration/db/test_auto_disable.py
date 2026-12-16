"""An endpoint failing for five days is disabled (FR-END-05)."""

import asyncpg

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass

from .conftest import Shop, _endpoint, _worker


async def test_an_endpoint_failing_for_five_days_is_disabled(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    failing = await _endpoint(owner, shop, 2)
    await _endpoint(owner, shop, 1)  # new, so not failing for 5 days
    w = _worker(uow)
    for lease in await w.claim(shop.tenant):
        started = await w.start(lease)
        assert started is not None
        assert await w.record(lease, started, Outcome(None, ErrorClass.TIMEOUT))
    await owner.execute(
        "UPDATE endpoints SET created_at = now() - interval '6 days' WHERE id = $1", failing
    )
    async with uow.begin(tenant_id=shop.tenant) as repos:
        disabled = await repos.endpoints.disable_failing("failing")
    assert disabled == [failing]
    row = await owner.fetchrow(
        "SELECT enabled, disabled_reason FROM endpoints WHERE id = $1", failing
    )
    assert tuple(row) == (False, "failing")
