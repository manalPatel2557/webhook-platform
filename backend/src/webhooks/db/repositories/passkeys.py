"""Passkey credentials and single-use challenges (FR-AUTH-02). Global tables, like `users`."""

import builtins
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.errors import ConflictError


class SqlPasskeyRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add_challenge(
        self, challenge_id: str, challenge: bytes, user_id: str | None, lifetime: timedelta
    ) -> None:
        await self._conn.execute(text("DELETE FROM passkey_challenges WHERE expires_at < now()"))
        await self._conn.execute(
            text(
                "INSERT INTO passkey_challenges (id, challenge, user_id, expires_at)"
                " VALUES (:id, :challenge, :user, now() + :lifetime)"
            ),
            {"id": challenge_id, "challenge": challenge, "user": user_id, "lifetime": lifetime},
        )

    async def take_challenge(self, challenge_id: str) -> tuple[bytes, str | None] | None:
        """Deleted on first use, so a challenge never verifies twice."""
        row = (
            await self._conn.execute(
                text(
                    "DELETE FROM passkey_challenges WHERE id = :id AND expires_at > now()"
                    " RETURNING challenge, user_id"
                ),
                {"id": challenge_id},
            )
        ).first()
        return (bytes(row.challenge), row.user_id) if row else None

    async def add(
        self, user_id: str, credential_id: bytes, public_key: bytes, sign_count: int
    ) -> None:
        try:
            await self._conn.execute(
                text(
                    "INSERT INTO passkey_credentials (credential_id, user_id, public_key,"
                    " sign_count) VALUES (:id, :user, :key, :count)"
                ),
                {"id": credential_id, "user": user_id, "key": public_key, "count": sign_count},
            )
        except IntegrityError as exc:  # the primary key; the transaction rolls back
            raise ConflictError("This passkey is already registered.") from exc

    async def of_user(self, user_id: str) -> builtins.list[bytes]:
        result = await self._conn.execute(
            text("SELECT credential_id FROM passkey_credentials WHERE user_id = :user"),
            {"user": user_id},
        )
        return [bytes(v) for v in result.scalars()]

    async def get(self, credential_id: bytes) -> tuple[str, bytes, int] | None:
        """(user ID, public key, sign count), locked until commit for the sign-count update."""
        row = (
            await self._conn.execute(
                text(
                    "SELECT user_id, public_key, sign_count FROM passkey_credentials"
                    " WHERE credential_id = :id FOR UPDATE"
                ),
                {"id": credential_id},
            )
        ).first()
        return (row.user_id, bytes(row.public_key), row.sign_count) if row else None

    async def used(self, credential_id: bytes, sign_count: int) -> None:
        await self._conn.execute(
            text(
                "UPDATE passkey_credentials SET sign_count = :count, last_used_at = now()"
                " WHERE credential_id = :id"
            ),
            {"id": credential_id, "count": sign_count},
        )
