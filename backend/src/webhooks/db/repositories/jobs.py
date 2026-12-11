"""Delivery jobs, the API side (FR-END-09). Claiming and recording are the worker's (M4)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


class SqlJobRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def cancel_waiting(self, endpoint_ids: list[str], reason: str) -> int:
        result = await self._conn.execute(
            text(
                "UPDATE delivery_jobs SET status = 'cancelled', cancel_reason = :reason,"
                " finished_at = now(), updated_at = now()"
                " WHERE endpoint_id = ANY(CAST(:ids AS text[]))"
                " AND status IN ('pending', 'retrying')"
            ),
            {"ids": endpoint_ids, "reason": reason},
        )
        return result.rowcount
