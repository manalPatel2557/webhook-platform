"""The worker's housekeeping pass (C.5.8, DB-17, C.8.6; DR-06, DR-08, DR-12, FR-OPS-09).

Each pass purges expired sessions, then visits every tenant in its own transactions: a
tenant being deleted loses its rows batch by batch and, when none is left, its name; any
other tenant loses expired idempotency records, messages and jobs past retention (after
encrypted S3 export & verification when object-storage archiving is enabled), and the
soft-deleted endpoints and applications nothing refers to any more. Every batch commits on
its own, so a pass never holds locks for long, and a crash loses at most one batch of work.

It also disables failing endpoints (FR-END-05): no success for 5 days and a failed attempt in
the last day, recorded with reason `failing`; their waiting jobs are cancelled (FR-END-09)
and the owners are notified (FR-END-06).
"""

import base64
import gzip
import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import date

from webhooks.domain.endpoints import FAILING
from webhooks.domain.ports import ObjectStorage, SecretCipher, UnitOfWork, UrlGuard
from webhooks.domain.secrets import SealedSecret, archive_context
from webhooks.services.endpoints import disable_and_cancel

log = logging.getLogger(__name__)

MAX_BATCHES = 20  # per tenant and kind of work in one pass, so one tenant cannot hog it


@dataclass(frozen=True)
class ArchiveConfig:
    """S3 object storage configuration for encrypted cold retention archives (FR-OPS-09)."""

    endpoint_url: str
    bucket: str
    region: str
    access_key: str
    secret_key: str
    prefix: str = "archives"
    allow_private: bool = False  # a store on the operator's own network: plain http, private IP

    @classmethod
    def from_env(cls) -> "ArchiveConfig | None":
        url = os.environ.get("WEBHOOK_ARCHIVE_S3_URL", "").strip()
        if not url:
            return None
        access_key = os.environ.get("WEBHOOK_ARCHIVE_S3_ACCESS_KEY", "").strip()
        secret_key = os.environ.get("WEBHOOK_ARCHIVE_S3_SECRET_KEY", "").strip()
        if not access_key or not secret_key:
            raise ValueError("WEBHOOK_ARCHIVE_S3_URL needs ..._ACCESS_KEY and ..._SECRET_KEY")
        return cls(
            endpoint_url=url,
            bucket=os.environ.get("WEBHOOK_ARCHIVE_S3_BUCKET", "webhook-archives"),
            region=os.environ.get("WEBHOOK_ARCHIVE_S3_REGION", "us-east-1"),
            access_key=access_key,
            secret_key=secret_key,
            prefix=os.environ.get("WEBHOOK_ARCHIVE_S3_PREFIX", "archives"),
            allow_private=os.environ.get("WEBHOOK_ARCHIVE_S3_ALLOW_PRIVATE", "false") == "true",
        )


def archive_object_key(prefix: str, tenant_id: str, day: date) -> str:
    clean = prefix.strip("/")
    tail = f"{tenant_id}/{day.isoformat()}.jsonl.gz.enc"
    return f"{clean}/{tail}" if clean else tail


def pack_archive_blob(tenant_id: str, day: date, sealed: SealedSecret) -> bytes:
    """Serialize an AES-256-GCM sealed archive blob into a self-describing JSON envelope."""
    doc = {
        "v": 1,
        "tenant_id": tenant_id,
        "date": day.isoformat(),
        "nonce": base64.b64encode(sealed.nonce).decode(),
        "wrapped_data_key": base64.b64encode(sealed.wrapped_data_key).decode(),
        "data_key_id": sealed.data_key_id,
        "ciphertext": base64.b64encode(sealed.ciphertext).decode(),
    }
    return json.dumps(doc, separators=(",", ":")).encode()


def unpack_archive_blob(blob: bytes) -> tuple[str, str, SealedSecret]:
    doc = json.loads(blob)
    return (
        doc["tenant_id"],
        doc["date"],
        SealedSecret(
            ciphertext=base64.b64decode(doc["ciphertext"]),
            nonce=base64.b64decode(doc["nonce"]),
            wrapped_data_key=base64.b64decode(doc["wrapped_data_key"]),
            data_key_id=doc["data_key_id"],
        ),
    )


class MaintenanceService:
    def __init__(
        self,
        uow: UnitOfWork,
        retention_days: int,
        *,
        cipher: SecretCipher | None = None,
        storage: ObjectStorage | None = None,
        guard: UrlGuard | None = None,
        archive: ArchiveConfig | None = None,
    ) -> None:
        if not 1 <= retention_days <= 90:
            raise ValueError("retention_days must be 1-90 (DR-08)")
        self._uow = uow
        self._days = retention_days
        self._cipher = cipher
        self._storage = storage
        self._guard = guard
        self._archive = archive
        if archive is not None and (cipher is None or storage is None or guard is None):
            # else retention would purge only archived days and never purge anything
            raise ValueError("archiving needs a cipher, object storage and a URL guard")

    async def run_once(self) -> None:
        async with self._uow.advisory_lock("webhooks:maintenance") as acquired:
            if not acquired:
                return
            async with self._uow.begin() as repos:  # a lookup function and the global table
                await repos.maintenance.purge_sessions()
                tenants = await repos.maintenance.tenants()
            for tenant_id, status in tenants:
                try:
                    if status == "deleting":
                        await self._delete_tenant(tenant_id)
                    else:
                        await self._tidy(tenant_id)
                except Exception:  # one tenant's failure must not stop the others
                    log.exception("Maintenance failed", extra={"tenant_id": tenant_id})

    async def _delete_tenant(self, tenant_id: str) -> None:
        for _ in range(MAX_BATCHES):
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                if await repos.maintenance.purge_tenant():
                    continue
                await repos.maintenance.finish_tenant_deletion(tenant_id)
                log.info("Tenant deleted", extra={"tenant_id": tenant_id})
                return

    async def _archive_expired_days(self, tenant_id: str) -> None:
        """FR-OPS-09: export, encrypt, upload and HEAD-verify each past-retention day."""
        if (
            self._archive is None
            or self._cipher is None
            or self._storage is None
            or self._guard is None
        ):
            return
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            days = await repos.maintenance.unarchived_days_before(self._days)
        for day in days:
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                records = await repos.maintenance.export_day(day)
            raw_jsonl = "\n".join(json.dumps(r, separators=(",", ":")) for r in records).encode()
            compressed = gzip.compress(raw_jsonl)
            ctx = archive_context(tenant_id, day.isoformat())
            sealed = await self._cipher.seal(compressed, ctx)
            blob = pack_archive_blob(tenant_id, day, sealed)
            sha256_hex = hashlib.sha256(blob).hexdigest()
            key = archive_object_key(self._archive.prefix, tenant_id, day)
            address = (await self._guard.check(self._archive.endpoint_url))[0]
            outcome = await self._storage.put_object(
                self._archive.endpoint_url,
                address,
                bucket=self._archive.bucket,
                region=self._archive.region,
                access_key=self._archive.access_key,
                secret_key=self._archive.secret_key,
                key=key,
                body=blob,
                metadata={"tenant-id": tenant_id, "archive-date": day.isoformat()},
            )
            if outcome.error is not None:
                log.warning(
                    "Archive upload failed; deferring purge",
                    extra={"tenant_id": tenant_id},
                )
                return
            size = await self._storage.head_object(
                self._archive.endpoint_url,
                address,
                bucket=self._archive.bucket,
                region=self._archive.region,
                access_key=self._archive.access_key,
                secret_key=self._archive.secret_key,
                key=key,
            )
            if size != len(blob):
                log.warning(
                    "Archive verification mismatch; deferring purge",
                    extra={"tenant_id": tenant_id},
                )
                return
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                await repos.maintenance.mark_day_archived(day, key, len(records), sha256_hex)

    async def _tidy(self, tenant_id: str) -> None:
        archive_enabled = self._archive is not None
        if archive_enabled:
            await self._archive_expired_days(tenant_id)
        for _ in range(MAX_BATCHES):
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                done = (
                    await repos.maintenance.purge_idempotency()
                    + await repos.maintenance.purge_retention(
                        self._days, only_archived=archive_enabled
                    )
                ) == 0
            if done:
                break
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.maintenance.remove_deleted_resources()
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            failing = await repos.endpoints.disable_failing(FAILING)
            await disable_and_cancel(repos, failing)
            for endpoint_id in failing:
                await repos.notices.fold(endpoint_id, disabled=True)  # FR-END-06
        if failing:
            log.info("Failing endpoints disabled", extra={"tenant_id": tenant_id})
