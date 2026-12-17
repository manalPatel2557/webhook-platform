"""The audit chain verifier finds the first altered event (FR-OPS-01, FR-OPS-02)."""

import asyncio

import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.audit import AuditEvent
from webhooks.services.audit import AuditService

from ..conftest import _url
from .conftest import Shop


async def test_the_verifier_reports_the_first_altered_event(
    owner: asyncpg.Connection, shop: Shop
) -> None:
    engine = create_async_engine(_url("OWNER", "webhooks_test"))
    uow = SqlUnitOfWork(engine)
    try:
        for action in ("a.one", "a.two", "a.three"):
            async with uow.begin(tenant_id=shop.tenant) as repos:
                await repos.audit.append(AuditEvent(shop.tenant, "system", None, action))
        assert dict(await AuditService(uow).verify())[shop.tenant] is None
        second = await owner.fetchval(
            "SELECT id FROM audit_events WHERE tenant_id = $1 AND action = 'a.two'", shop.tenant
        )
        await owner.execute("UPDATE audit_events SET action = 'a.hidden' WHERE id = $1", second)
        assert dict(await AuditService(uow).verify())[shop.tenant] == second
    finally:
        await engine.dispose()


async def test_concurrent_appends_and_isolated_tampering_detection(
    owner: asyncpg.Connection, shop: Shop
) -> None:
    other = new_id("ten")
    await owner.execute("INSERT INTO tenants (id, name) VALUES ($1, 'Other')", other)
    engine = create_async_engine(_url("APP", "webhooks_test"), pool_size=25)
    owner_engine = create_async_engine(_url("OWNER", "webhooks_test"))
    uow = SqlUnitOfWork(engine)
    try:

        async def append_one(i: int) -> None:
            async with uow.begin(tenant_id=shop.tenant) as repos:
                await repos.audit.append(AuditEvent(shop.tenant, "system", None, f"c.{i}"))

        await asyncio.gather(*(append_one(i) for i in range(20)))
        async with uow.begin(tenant_id=other) as repos:
            await repos.audit.append(AuditEvent(other, "system", None, "other.one"))

        report = dict(await AuditService(SqlUnitOfWork(owner_engine)).verify())
        assert report[shop.tenant] is None
        assert report[other] is None

        # Deleting the last event in shop is caught (head mismatch -> 0), other tenant stays ok.
        last_id = await owner.fetchval(
            "SELECT max(id) FROM audit_events WHERE tenant_id = $1", shop.tenant
        )
        await owner.execute("DELETE FROM audit_events WHERE id = $1", last_id)
        report = dict(await AuditService(SqlUnitOfWork(owner_engine)).verify())
        assert report[shop.tenant] == 0
        assert report[other] is None
    finally:
        await engine.dispose()
        await owner_engine.dispose()
