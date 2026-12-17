"""Integration tests for S3 destinations (FR-DST-02) and encrypted S3 archives (FR-OPS-09)."""

import gzip
import json
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest

from webhooks.core.clock import SystemClock
from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.endpoints import KIND_S3
from webhooks.domain.retry_classes import ErrorClass
from webhooks.domain.secrets import SealedSecret, archive_context, destination_context
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.signing import signature_header
from webhooks.services.delivery import DeliveryService
from webhooks.services.maintenance import ArchiveConfig, MaintenanceService, unpack_archive_blob

from .conftest import CIPHER, TABLE, FakeGuard, Shop, _signed_endpoint


class _UnusedTransport:
    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        raise AssertionError("HTTP transport should not be called for S3 destinations")


class _MemoryS3:
    def __init__(self, *, fail_put: bool = False, corrupt_head: bool = False) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict[str, str]]] = {}
        self.fail_put = fail_put
        self.corrupt_head = corrupt_head

    async def put_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
        body: bytes,
        metadata: dict[str, str],
    ) -> Outcome:
        if self.fail_put:
            return Outcome(5, ErrorClass.HTTP, 503)
        self.objects[(bucket, key)] = (body, dict(metadata))
        return Outcome(5, status_code=200)

    async def head_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> int | None:
        item = self.objects.get((bucket, key))
        if item is None:
            return None
        return len(item[0]) + 1 if self.corrupt_head else len(item[0])

    async def get_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> bytes | None:
        item = self.objects.get((bucket, key))
        return item[0] if item else None


async def test_s3_destination_writes_object_with_webhook_metadata(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    cipher = CIPHER
    ep = await _signed_endpoint(owner, shop, 0, "https://s3.example.com")
    dest_cfg = {
        "bucket": "events",
        "region": "us-east-1",
        "prefix": "hooks",
        "access_key_id": "AKIA_TEST",
        "secret_access_key": "secret_test",
    }
    sealed: SealedSecret = await cipher.seal(
        json.dumps(dest_cfg).encode(), destination_context(shop.tenant, ep)
    )
    await owner.execute(
        "UPDATE endpoints SET kind = $2, destination_ciphertext = $3, destination_nonce = $4,"
        " destination_wrapped_key = $5, destination_key_id = $6 WHERE id = $1",
        ep,
        KIND_S3,
        sealed.ciphertext,
        sealed.nonce,
        sealed.wrapped_data_key,
        sealed.data_key_id,
    )
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " VALUES ($1, $2, $3, $4, 'pending')",
        shop.tenant,
        job,
        shop.message,
        ep,
    )
    s3 = _MemoryS3()
    worker = DeliveryService(
        uow,
        "w-s3",
        TABLE,
        cipher=cipher,
        guard=FakeGuard(),
        transport=_UnusedTransport(),
        sign=signature_header,
        clock=SystemClock(),
        s3=s3,
    )
    [lease] = await worker.claim(shop.tenant, per_endpoint_cap=1)
    assert await worker.deliver(lease) is True
    assert len(s3.objects) == 1
    (bucket, key), (body, metadata) = next(iter(s3.objects.items()))
    assert bucket == "events"
    assert key.startswith("hooks/")
    assert key.endswith(f"/{shop.message}.json")
    assert body == b"{}"
    assert metadata["webhook-id"] == shop.message
    assert metadata["webhook-signature"].startswith("v1,")


@pytest.mark.usefixtures("only_our_jobs")
async def test_retention_archives_encrypted_day_before_purge_and_aborts_on_failure(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    cipher = EnvelopeCipher(LocalKeyProvider(b"a" * 32))
    old_ts = datetime.now(UTC) - timedelta(days=45)
    old_day = old_ts.date()
    old_msg = new_id("msg")
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
        " body_size, created_at)"
        " VALUES ($1, $2, $3, 'order.old', $4, 2, $5)",
        shop.tenant,
        old_msg,
        shop.app,
        b"{}",
        old_ts,
    )
    cfg = ArchiveConfig("https://archive.example.com", "arch", "us-east-1", "ak", "sk", "pref")

    # Upload failure must NOT delete the message!
    failing_s3 = _MemoryS3(fail_put=True)
    await MaintenanceService(
        uow, 30, cipher=cipher, storage=failing_s3, guard=FakeGuard(), archive=cfg
    ).run_once()
    assert await owner.fetchval("SELECT count(*) FROM messages WHERE id = $1", old_msg) == 1

    # Verified upload archives encrypted blob and THEN purges the old message.
    ok_s3 = _MemoryS3()
    await MaintenanceService(
        uow, 30, cipher=cipher, storage=ok_s3, guard=FakeGuard(), archive=cfg
    ).run_once()
    assert await owner.fetchval("SELECT count(*) FROM messages WHERE id = $1", old_msg) == 0
    assert (
        await owner.fetchval(
            "SELECT count(*) FROM archived_days WHERE tenant_id = $1 AND archive_date = $2",
            shop.tenant,
            old_day,
        )
        == 1
    )
    [blob] = [b for (_, key), (b, _) in ok_s3.objects.items() if f"/{shop.tenant}/" in key]
    tenant_out, date_out, sealed_blob = unpack_archive_blob(blob)
    assert (tenant_out, date_out) == (shop.tenant, old_day.isoformat())
    plain = gzip.decompress(
        await cipher.open(sealed_blob, archive_context(shop.tenant, old_day.isoformat()))
    )
    rows = [json.loads(line) for line in plain.decode().splitlines() if line]
    assert any(r["id"] == old_msg for r in rows)


async def test_retention_never_archives_a_day_still_partly_inside_retention(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    cipher = EnvelopeCipher(LocalKeyProvider(b"a" * 32))
    cutoff_day = (datetime.now(UTC) - timedelta(days=30)).date()
    expired = datetime.combine(cutoff_day, datetime.min.time(), UTC) + timedelta(seconds=1)
    msg = new_id("msg")
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
        " body_size, created_at)"
        " VALUES ($1, $2, $3, 'order.edge', $4, 2, $5)",
        shop.tenant,
        msg,
        shop.app,
        b"{}",
        expired,
    )
    cfg = ArchiveConfig("https://archive.example.com", "arch", "us-east-1", "ak", "sk", "pref")
    await MaintenanceService(
        uow,
        30,
        cipher=cipher,
        storage=_MemoryS3(),
        guard=FakeGuard(),
        archive=cfg,
    ).run_once()
    assert (
        await owner.fetchval(
            "SELECT count(*) FROM archived_days WHERE tenant_id = $1 AND archive_date = $2",
            shop.tenant,
            cutoff_day,
        )
        == 0
    )
    assert await owner.fetchval("SELECT count(*) FROM messages WHERE id = $1", msg) == 1
