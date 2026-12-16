"""User sessions (DB-14).

`user_sessions` is insert-only for the API role; reads and logout go through the lookup
functions of migration 0002, so the API can never list other people's sessions.
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.accounts import StoredSession


class SqlSessionRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(
        self, user_id: str, token_hash: bytes, expires_at: datetime, family_id: str | None = None
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO user_sessions (user_id, token_hash, expires_at, family_id)"
                " VALUES (:u, :h, :e, :f)"
            ),
            {"u": user_id, "h": token_hash, "e": expires_at, "f": family_id},
        )

    async def add_refresh(
        self, user_id: str, family_id: str, token_hash: bytes, expires_at: datetime
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO refresh_tokens (user_id, family_id, token_hash, expires_at)"
                " VALUES (:u, :f, :h, :e)"
            ),
            {"u": user_id, "f": family_id, "h": token_hash, "e": expires_at},
        )

    async def use_refresh(self, token_hash: bytes) -> tuple[str, str, str] | None:
        row = (
            await self._conn.execute(
                text("SELECT user_id, family_id, outcome FROM lookup.use_refresh_token(:h)"),
                {"h": token_hash},
            )
        ).first()
        return (row.user_id, row.family_id, row.outcome) if row else None

    async def lookup(self, token_hash: bytes) -> StoredSession | None:
        row = (
            await self._conn.execute(
                text("SELECT user_id, expires_at, revoked_at FROM lookup.lookup_session(:h)"),
                {"h": token_hash},
            )
        ).first()
        return StoredSession(row.user_id, row.expires_at, row.revoked_at) if row else None

    async def revoke(self, token_hash: bytes) -> bool:
        result = await self._conn.execute(
            text("SELECT lookup.revoke_family(:h)"), {"h": token_hash}
        )
        return bool(result.scalar_one())
