"""The audit chain verifier finds the first altered event (FR-OPS-02)."""

import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine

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
