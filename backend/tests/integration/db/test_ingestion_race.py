"""FR-SEC-05 with FR-TRN-01: a transform endpoint added while an encrypting tenant's message is
being sealed must never get a plaintext transformed body; the send is refused for a retry."""

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core.clock import SystemClock
from webhooks.core.errors import ConflictError
from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import SealedSecret
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.services.ingestion import IngestionService

from ..conftest import _url
from .conftest import Shop


class _RacingCipher(EnvelopeCipher):
    """Adds a transform endpoint the first time it seals, between the two transactions."""

    def __init__(self, owner: asyncpg.Connection, shop: Shop) -> None:
        super().__init__(LocalKeyProvider(bytes(32)))
        self._owner, self._shop, self._done = owner, shop, False

    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret:
        if not self._done:
            self._done = True
            ep = new_id("ep")
            await self._owner.execute(
                "INSERT INTO endpoints (tenant_id, id, application_id, url, transform)"
                ' VALUES ($1, $2, $3, $4, \'{"id": {"$path": "id"}}\'::jsonb)',
                self._shop.tenant,
                ep,
                self._shop.app,
                "https://hooks.example.com/t",
            )
            await self._owner.execute(
                "INSERT INTO endpoint_filters (tenant_id, endpoint_id, pattern)"
                " VALUES ($1, $2, '*')",
                self._shop.tenant,
                ep,
            )
        return await super().seal(plaintext, context)


async def test_transform_endpoint_added_mid_send_is_refused_not_stored_unsealed(
    owner: asyncpg.Connection, shop: Shop
) -> None:
    await owner.execute("UPDATE tenants SET encrypt_payloads = true WHERE id = $1", shop.tenant)
    await owner.execute(
        "INSERT INTO event_types (tenant_id, name) VALUES ($1, 'race.evt')", shop.tenant
    )
    engine = create_async_engine(_url("APP", "webhooks_test"))  # ingestion is the API's
    try:
        service = IngestionService(SqlUnitOfWork(engine), SystemClock(), _RacingCipher(owner, shop))
        with pytest.raises(ConflictError):
            await service.send(shop.tenant, shop.app, "race.evt", {"id": "o1"}, None)
    finally:
        await engine.dispose()
    assert (
        await owner.fetchval(
            "SELECT count(*) FROM messages WHERE tenant_id = $1 AND event_type = 'race.evt'",
            shop.tenant,
        )
        == 0
    )
