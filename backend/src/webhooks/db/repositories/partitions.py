"""Partitions of `delivery_attempts` (DB-08, DB-19). Runs as the owner role only."""

from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def maintain_attempt_partitions(
    conn: AsyncConnection, today: date, days_ahead: int, retention_days: int
) -> list[tuple[str, str]]:
    """Create partitions up to `days_ahead` days after `today`, drop expired ones.

    Returns one `(action, partition name)` pair per change; an up-to-date table returns [].
    """
    result = await conn.execute(
        text(
            "SELECT action, partition_name"
            " FROM public.maintain_attempt_partitions(:today, :days_ahead, :retention_days)"
        ),
        {"today": today, "days_ahead": days_ahead, "retention_days": retention_days},
    )
    return [(row.action, row.partition_name) for row in result]
