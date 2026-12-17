"""The maintenance loop (C.5.8, C.8.6 "Deleting", DB-17) and the worker's probes (FR-OPS-03)."""

import asyncio
import json

import asyncpg
import pytest

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import SealedSecret
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.services.health import HealthService
from webhooks.services.maintenance import MaintenanceService
from webhooks.worker.health import serve

from .conftest import CIPHER, Shop, _endpoint


async def _count(owner: asyncpg.Connection, table: str, tenant: str) -> int:
    counts = {  # fixed statements, one per table
        "messages": "SELECT count(*) FROM messages WHERE tenant_id = $1",
        "delivery_jobs": "SELECT count(*) FROM delivery_jobs WHERE tenant_id = $1",
        "endpoints": "SELECT count(*) FROM endpoints WHERE tenant_id = $1",
        "applications": "SELECT count(*) FROM applications WHERE tenant_id = $1",
        "idempotency_records": "SELECT count(*) FROM idempotency_records WHERE tenant_id = $1",
    }
    n: int = await owner.fetchval(counts[table], tenant)
    return n


async def _age(owner: asyncpg.Connection, shop: Shop, days: int) -> None:
    await owner.execute(
        "UPDATE messages SET created_at = now() - make_interval(days => $2) WHERE id = $1",
        shop.message,
        days,
    )


async def test_retention_removes_old_finished_work_only(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    await _endpoint(owner, shop, 2)
    await _age(owner, shop, 31)
    await owner.execute(
        "INSERT INTO idempotency_records (tenant_id, idempotency_key, fingerprint, message_id,"
        " response, expires_at) VALUES ($1, 'k', $2, $3, '{}', now() - interval '1 minute')",
        shop.tenant,
        bytes(32),
        shop.message,
    )
    service = MaintenanceService(uow, 30)

    await service.run_once()  # both jobs still pending: they and the message stay
    assert await _count(owner, "delivery_jobs", shop.tenant) == 2
    assert await _count(owner, "idempotency_records", shop.tenant) == 0  # expired

    await owner.execute(
        "UPDATE delivery_jobs SET status = 'succeeded', finished_at = now() WHERE tenant_id = $1",
        shop.tenant,
    )
    await service.run_once()
    assert await _count(owner, "delivery_jobs", shop.tenant) == 0
    assert await _count(owner, "messages", shop.tenant) == 0


async def test_retention_keeps_recent_messages(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    await _endpoint(owner, shop, 1)
    await _age(owner, shop, 29)
    await owner.execute(  # this tenant only: other tests' jobs may be in flight
        "UPDATE delivery_jobs SET status = 'dead', finished_at = now() WHERE tenant_id = $1",
        shop.tenant,
    )
    await MaintenanceService(uow, 30).run_once()
    assert await _count(owner, "messages", shop.tenant) == 1


async def test_deleted_endpoints_and_archived_apps_go_once_nothing_refers_to_them(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    kept = await _endpoint(owner, shop, 1)  # its job still refers to it
    gone = await _endpoint(owner, shop, 0)
    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, ciphertext, nonce,"
        " wrapped_data_key, data_key_id, valid_from) VALUES ($1, $2, 1, '\\x00', $3, '\\x00',"
        " 'k', now())",
        shop.tenant,
        gone,
        bytes(12),
    )
    await owner.execute("UPDATE endpoints SET deleted_at = now(), enabled = false")
    await owner.execute("UPDATE applications SET archived_at = now()")
    await MaintenanceService(uow, 30).run_once()
    ids = {
        r["id"]
        for r in await owner.fetch("SELECT id FROM endpoints WHERE tenant_id = $1", shop.tenant)
    }
    assert ids == {kept}
    assert await _count(owner, "applications", shop.tenant) == 1  # its message remains


async def test_a_send_in_flight_holds_the_tenant_in_deleting(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    from .conftest import OK, _worker

    await _endpoint(owner, shop, 2)
    w = _worker(uow)
    [lease, _second] = await w.claim(shop.tenant)
    started = await w.start(lease)
    assert started is not None
    await owner.execute(
        "UPDATE delivery_jobs SET status = 'cancelled', finished_at = now(),"
        " lease_owner = NULL, lease_until = NULL WHERE tenant_id = $1 AND id <> $2",
        shop.tenant,
        lease.job_id,
    )
    await owner.execute(
        "UPDATE tenants SET status = 'deleting', deletion_requested_at = now() WHERE id = $1",
        shop.tenant,
    )
    service = MaintenanceService(uow, 30)
    await service.run_once()
    assert await _count(owner, "delivery_jobs", shop.tenant) == 1
    assert (
        await owner.fetchval(
            "SELECT count(*) FROM delivery_attempts WHERE tenant_id = $1", shop.tenant
        )
        == 1
    )
    assert (
        await owner.fetchval("SELECT status FROM tenants WHERE id = $1", shop.tenant) == "deleting"
    )
    # The open attempt is still intact so RECORD commits cleanly after maintenance ran.
    assert await w.record(lease, started, OK)

    await service.run_once()
    row = await owner.fetchrow("SELECT name, status FROM tenants WHERE id = $1", shop.tenant)
    assert (row["name"], row["status"]) == (None, "deleted")


async def test_one_failing_tenant_does_not_stop_the_others(
    uow: SqlUnitOfWork,
    shop: Shop,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    service = MaintenanceService(uow, 30)

    async def broken(tenant_id: str) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "_tidy", broken)
    await service.run_once()
    assert "Maintenance failed" in caplog.text


def test_retention_must_be_1_to_90_days(uow: SqlUnitOfWork) -> None:
    with pytest.raises(ValueError, match="1-90"):
        MaintenanceService(uow, 91)


class _NoKeys(EnvelopeCipher):
    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret:
        raise TimeoutError("provider down")


async def _get(port: int, request: bytes) -> tuple[int, dict[str, object]]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(request)
    raw = await reader.read()
    writer.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    return int(head.split(b" ")[1]), json.loads(body)


async def test_worker_probes(uow: SqlUnitOfWork) -> None:
    ready = await serve(HealthService(uow, CIPHER), 0)
    down = await serve(HealthService(uow, _NoKeys(LocalKeyProvider(bytes(32)))), 0)
    port, down_port = (s.sockets[0].getsockname()[1] for s in (ready, down))
    try:
        assert await _get(port, b"GET /healthz HTTP/1.1\r\n\r\n") == (200, {"status": "ok"})
        assert await _get(port, b"GET /readyz HTTP/1.1\r\n\r\n") == (
            200,
            {"status": "ok", "failing": []},
        )
        assert await _get(down_port, b"GET /readyz HTTP/1.1\r\n\r\n") == (
            503,
            {"status": "unavailable", "failing": ["key_provider"]},
        )
        assert (await _get(port, b"garbage\r\n"))[0] == 404
    finally:
        ready.close()
        down.close()
