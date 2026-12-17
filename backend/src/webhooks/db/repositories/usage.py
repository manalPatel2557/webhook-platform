"""Daily usage metering per tenant per UTC day (FR-BIL-01 to FR-BIL-03)."""

from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.usage import DailyUsage


class SqlUsageRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def record_message(self, usage_date: date) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO daily_usage (tenant_id, usage_date, shard, messages_accepted)"
                " VALUES (current_setting('app.tenant_id'), :day,"
                " floor(random() * 16)::smallint, 1)"  # one of 16 rows: no hot row lock
                " ON CONFLICT (tenant_id, usage_date, shard)"
                " DO UPDATE SET messages_accepted = daily_usage.messages_accepted + 1"
            ),
            {"day": usage_date},
        )

    async def record_attempt(self, usage_date: date, bytes_delivered: int) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO daily_usage (tenant_id, usage_date, shard,"
                " delivery_attempts, bytes_delivered)"
                " VALUES (current_setting('app.tenant_id'), :day,"
                " floor(random() * 16)::smallint, 1, :bytes)"
                " ON CONFLICT (tenant_id, usage_date, shard) DO UPDATE SET"
                " delivery_attempts = daily_usage.delivery_attempts + 1,"
                " bytes_delivered = daily_usage.bytes_delivered + EXCLUDED.bytes_delivered"
            ),
            {"day": usage_date, "bytes": bytes_delivered},
        )

    async def month_messages(self, month_start: date, month_end: date) -> int:
        total = await self._conn.scalar(
            text(
                "SELECT COALESCE(SUM(messages_accepted), 0) FROM daily_usage"
                " WHERE usage_date >= :start AND usage_date <= :end"
            ),
            {"start": month_start, "end": month_end},
        )
        return int(total or 0)

    async def daily_range(self, since: date, until: date) -> list[DailyUsage]:
        rows = await self._conn.execute(
            text(
                "SELECT usage_date, SUM(messages_accepted) AS messages_accepted,"
                " SUM(delivery_attempts) AS delivery_attempts,"
                " SUM(bytes_delivered) AS bytes_delivered FROM daily_usage"
                " WHERE usage_date >= :since AND usage_date <= :until"
                " GROUP BY usage_date ORDER BY usage_date ASC"
            ),
            {"since": since, "until": until},
        )
        return [
            DailyUsage(
                r.usage_date,
                int(r.messages_accepted),
                int(r.delivery_attempts),
                int(r.bytes_delivered),
            )
            for r in rows
        ]
