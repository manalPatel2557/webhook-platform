"""API keys (FR-KEY-01 to 03). The API role can never read `secret_hash` (C.5.4); key
authentication reads it through `lookup.lookup_api_key` (block 4)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.api_keys import ApiKey, StoredApiKey
from webhooks.domain.ports import After

# Two fixed queries, chosen in code: SQL is never assembled from pieces (CLAUDE.md)
_FIRST = text(
    "SELECT id, name, scopes, created_at, last_used_at, revoked_at FROM api_keys"
    " ORDER BY created_at DESC, id DESC LIMIT :limit"
)
_AFTER = text(
    "SELECT id, name, scopes, created_at, last_used_at, revoked_at FROM api_keys"
    " WHERE (created_at, id) < (:at, :id) ORDER BY created_at DESC, id DESC LIMIT :limit"
)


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

    async def list(self, limit: int, after: After) -> list[ApiKey]:
        if after is None:
            result = await self._conn.execute(_FIRST, {"limit": limit})
        else:
            result = await self._conn.execute(
                _AFTER, {"limit": limit, "at": after[0], "id": after[1]}
            )
        return [
            ApiKey(r.id, r.name, list(r.scopes), r.created_at, r.last_used_at, r.revoked_at)
            for r in result
        ]

    async def lookup(self, key_id: str) -> StoredApiKey | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT tenant_id, secret_hash, scopes, revoked_at"
                    " FROM lookup.lookup_api_key(:id)"
                ),
                {"id": key_id},
            )
        ).first()
        if row is None:
            return None
        return StoredApiKey(row.tenant_id, row.secret_hash, list(row.scopes), row.revoked_at)

    async def touch_last_used(self, key_id: str) -> None:
        # at most one write a minute per key, not one per request
        await self._conn.execute(
            text(
                "UPDATE api_keys SET last_used_at = now() WHERE id = :id"
                " AND (last_used_at IS NULL OR last_used_at < now() - interval '1 minute')"
            ),
            {"id": key_id},
        )

    async def revoke_all(self) -> None:
        await self._conn.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE revoked_at IS NULL")
        )  # RLS limits it to the tenant in context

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
