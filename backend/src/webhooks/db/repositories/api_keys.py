"""API keys (FR-KEY-01 to 03). The API role can never read `secret_hash` (C.5.4); key
authentication reads it through `lookup.lookup_api_key` (block 4)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.api_keys import ApiKey


class SqlApiKeyRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, key: ApiKey, secret_hash: bytes, created_by: str, tenant_id: str) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO api_keys (tenant_id, id, name, secret_hash, scopes, created_by,"
                " created_at) VALUES (:t, :id, :name, :hash, :scopes, :by, :at)"
            ),
            {
                "t": tenant_id,
                "id": key.id,
                "name": key.name,
                "hash": secret_hash,
                "scopes": key.scopes,
                "by": created_by,
                "at": key.created_at,
            },
        )

    async def list(self, limit: int) -> list[ApiKey]:
        result = await self._conn.execute(
            text(
                "SELECT id, name, scopes, created_at, last_used_at, revoked_at FROM api_keys"
                " ORDER BY created_at DESC, id DESC LIMIT :limit"
            ),
            {"limit": limit},
        )
        return [
            ApiKey(r.id, r.name, list(r.scopes), r.created_at, r.last_used_at, r.revoked_at)
            for r in result
        ]

    async def revoke(self, key_id: str) -> bool | None:
        revoked = await self._conn.execute(
            text(
                "UPDATE api_keys SET revoked_at = now()"
                " WHERE id = :id AND revoked_at IS NULL RETURNING id"
            ),
            {"id": key_id},
        )
        if revoked.first():
            return True
        exists = await self._conn.execute(
            text("SELECT 1 FROM api_keys WHERE id = :id"), {"id": key_id}
        )
        return False if exists.first() else None
