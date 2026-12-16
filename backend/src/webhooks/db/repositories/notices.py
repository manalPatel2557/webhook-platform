"""Failure notices (FR-END-06): RECORD folds events in; the worker claims, sends, records."""

import builtins
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.notices import NOTICE_INTERVAL, Notice


class SqlNoticeRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def fold(self, endpoint_id: str, *, disabled: bool = False, dead: int = 0) -> None:
        """Add an event to the endpoint's open notice, or open one. A new notice waits until
        an hour after the endpoint's last sent notice."""
        await self._conn.execute(
            text(
                "INSERT INTO notices (tenant_id, endpoint_id, disabled, dead_jobs,"
                " next_attempt_at) SELECT current_setting('app.tenant_id'), :endpoint,"
                " :disabled, :dead, GREATEST(now(), COALESCE((SELECT max(sent_at)"
                "  FROM notices WHERE endpoint_id = :endpoint) + :interval, now()))"
                " ON CONFLICT (tenant_id, endpoint_id) WHERE sent_at IS NULL AND failed_at IS NULL"
                " DO UPDATE SET disabled = notices.disabled OR EXCLUDED.disabled,"
                " dead_jobs = notices.dead_jobs + EXCLUDED.dead_jobs, last_at = now()"
            ),
            {
                "endpoint": endpoint_id,
                "disabled": disabled,
                "dead": dead,
                "interval": NOTICE_INTERVAL,
            },
        )

    async def claim_due(self, limit: int, lease: timedelta) -> builtins.list[Notice]:
        result = await self._conn.execute(
            text(
                "WITH due AS (SELECT id FROM notices WHERE sent_at IS NULL AND failed_at IS NULL"
                " AND next_attempt_at <= now() ORDER BY next_attempt_at LIMIT :limit"
                " FOR UPDATE SKIP LOCKED),"
                " claimed AS (UPDATE notices n SET next_attempt_at = now() + :lease,"
                " attempts = n.attempts + 1 FROM due WHERE n.id = due.id RETURNING n.*)"
                " SELECT n.id, n.tenant_id, n.endpoint_id, e.application_id, e.url, n.disabled,"
                " n.dead_jobs, n.first_at, n.last_at, n.attempts, n.sent_at FROM claimed n"
                " JOIN endpoints e ON e.tenant_id = n.tenant_id AND e.id = n.endpoint_id"
            ),
            {"limit": limit, "lease": lease},
        )
        return [_notice(row) for row in result]

    async def sent(self, notice_id: int) -> None:
        await self._conn.execute(
            text("UPDATE notices SET sent_at = now() WHERE id = :id"), {"id": notice_id}
        )

    async def failed(self, notice_id: int, retry_in: timedelta | None) -> None:
        """Retry after `retry_in`, or give up (None)."""
        await self._conn.execute(
            text(
                "UPDATE notices SET next_attempt_at = now() + COALESCE(CAST(:retry AS interval),"
                " interval '0'), failed_at = CASE WHEN CAST(:retry AS interval) IS NULL"
                " THEN now() END WHERE id = :id"
            ),
            {"id": notice_id, "retry": retry_in},
        )

    async def recipients(self, tenant_id: str) -> builtins.list[str]:
        result = await self._conn.execute(
            text("SELECT email FROM lookup.notice_recipients(:t)"), {"t": tenant_id}
        )
        return list(result.scalars())

    async def for_application(self, application_id: str) -> builtins.list[Notice]:
        """The portal's view: the newest notices of one application's endpoints."""
        result = await self._conn.execute(
            text(
                "SELECT n.id, n.tenant_id, n.endpoint_id, e.application_id, e.url, n.disabled,"
                " n.dead_jobs, n.first_at, n.last_at, n.attempts, n.sent_at FROM notices n"
                " JOIN endpoints e ON e.tenant_id = n.tenant_id AND e.id = n.endpoint_id"
                " WHERE e.application_id = :app ORDER BY n.last_at DESC LIMIT 50"
            ),
            {"app": application_id},
        )
        return [_notice(row) for row in result]


def _notice(row: Row[Any]) -> Notice:
    return Notice(
        row.id,
        row.tenant_id,
        row.endpoint_id,
        row.application_id,
        urlsplit(row.url).hostname or "",
        row.disabled,
        row.dead_jobs,
        row.first_at,
        row.last_at,
        row.attempts,
        row.sent_at,
    )
