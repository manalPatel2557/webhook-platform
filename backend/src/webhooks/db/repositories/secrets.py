"""Endpoint signing secrets, stored sealed (FR-SEC-01, NFR-SEC-04, DB-18)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.secrets import SealedSecret, SecretVersion


class SqlSecretRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add_version(self, endpoint_id: str, secret: SecretVersion) -> None:
        sealed = secret.sealed
        await self._conn.execute(
            text(
                "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
                " nonce, wrapped_data_key, data_key_id, valid_from, valid_until)"
                " VALUES (current_setting('app.tenant_id'), :endpoint, :version, :scheme,"
                " :ciphertext, :nonce, :wrapped, :key_id, :valid_from, :valid_until)"
            ),
            {
                "endpoint": endpoint_id,
                "version": secret.version,
                "scheme": secret.scheme,
                "ciphertext": sealed.ciphertext,
                "nonce": sealed.nonce,
                "wrapped": sealed.wrapped_data_key,
                "key_id": sealed.data_key_id,
                "valid_from": secret.valid_from,
                "valid_until": secret.valid_until,
            },
        )

    async def active_versions(self, endpoint_id: str, now: datetime) -> list[SecretVersion]:
        result = await self._conn.execute(
            text(
                "SELECT * FROM endpoint_secrets WHERE endpoint_id = :endpoint"
                " AND valid_from <= :now AND (valid_until IS NULL OR valid_until > :now)"
                " ORDER BY version"
            ),
            {"endpoint": endpoint_id, "now": now},
        )
        return [_version(row) for row in result]

    async def all_versions(self) -> list[tuple[str, SecretVersion]]:
        result = await self._conn.execute(
            # explicit as well as RLS: a superuser owner (the restore test) bypasses RLS
            text(
                "SELECT * FROM endpoint_secrets"
                " WHERE tenant_id = current_setting('app.tenant_id')"
                " ORDER BY endpoint_id, version"
            )
        )
        return [(row.endpoint_id, _version(row)) for row in result]


def _version(row: Row[Any]) -> SecretVersion:
    return SecretVersion(
        row.version,
        row.scheme,
        SealedSecret(row.ciphertext, row.nonce, row.wrapped_data_key, row.data_key_id),
        row.valid_from,
        row.valid_until,
    )
