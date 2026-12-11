"""Users (FR-AUTH-01). A global identity table: no RLS; emails are stored normalised."""

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.errors import ConflictError
from webhooks.domain.accounts import User


class SqlUserRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def get(self, user_id: str) -> User | None:
        return await self._one("SELECT id, email, password_hash FROM users WHERE id = :v", user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self._one("SELECT id, email, password_hash FROM users WHERE email = :v", email)

    async def add(self, user: User) -> None:
        try:
            await self._conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :email, :hash)"),
                {"id": user.id, "email": user.email, "hash": user.password_hash},
            )
        except IntegrityError as exc:  # users_email_uq; the transaction rolls back
            raise ConflictError("This email is already registered.") from exc

    async def _one(self, query: str, value: str) -> User | None:
        row = (await self._conn.execute(text(query), {"v": value})).first()
        return User(row.id, row.email, row.password_hash) if row else None
