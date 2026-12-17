"""Reads for the delivery log: routes 28-31 (FR-LOG-01, 02, 06).

Optional filters are bound parameters that switch themselves off when NULL
(`CAST(:x AS text) IS NULL OR ...`), so each list is one fixed statement and no SQL is ever
assembled. Lists page by keyset on (time, id), newest first.
"""

import builtins
import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.logs import (
    Attempt,
    AttemptStatus,
    Delivery,
    MessageDetail,
    MessageFilter,
    MessageSummary,
)
from webhooks.domain.ports import After
from webhooks.domain.secrets import SealedSecret

_MESSAGES = text(
    "SELECT m.id, m.event_type, m.created_at, m.body_size, s.status FROM messages m"
    " CROSS JOIN LATERAL (SELECT CASE"
    " WHEN count(*) = 0 THEN 'no_endpoints'"
    " WHEN bool_or(j.status IN ('pending', 'retrying', 'in_flight')) THEN 'pending'"
    " WHEN bool_or(j.status IN ('dead', 'cancelled')) THEN 'failed'"
    " ELSE 'succeeded' END AS status"
    " FROM delivery_jobs j WHERE j.tenant_id = m.tenant_id AND j.message_id = m.id) s"
    " WHERE m.application_id = :app"
    " AND (CAST(:event_type AS text) IS NULL OR m.event_type = :event_type)"
    " AND (CAST(:status AS text) IS NULL OR s.status = :status)"
    " AND (CAST(:since AS timestamptz) IS NULL OR m.created_at >= :since)"
    " AND (CAST(:until AS timestamptz) IS NULL OR m.created_at < :until)"
    " AND (CAST(:at AS timestamptz) IS NULL OR (m.created_at, m.id) < (:at, :id))"
    " ORDER BY m.created_at DESC, m.id DESC LIMIT :limit"
)
_MESSAGE = text(
    "SELECT m.id, m.event_type, m.created_at, m.body_size, s.status, m.body, m.body_nonce,"
    " m.body_wrapped_key, m.body_key_id FROM messages m"
    " CROSS JOIN LATERAL (SELECT CASE"
    " WHEN count(*) = 0 THEN 'no_endpoints'"
    " WHEN bool_or(j.status IN ('pending', 'retrying', 'in_flight')) THEN 'pending'"
    " WHEN bool_or(j.status IN ('dead', 'cancelled')) THEN 'failed'"
    " ELSE 'succeeded' END AS status"
    " FROM delivery_jobs j WHERE j.tenant_id = m.tenant_id AND j.message_id = m.id) s"
    " WHERE m.application_id = :app AND m.id = :id"
)
_DELIVERIES = text(
    "SELECT endpoint_id, id AS job_id, status, attempt_count, last_error_class,"
    " CASE WHEN finished_at IS NULL THEN next_attempt_at END AS next_attempt_at"
    " FROM delivery_jobs WHERE message_id = :id ORDER BY created_at, id"
)
# One fixed query per list, so even a generic plan keys on the message or the endpoint index
# (fixed literals only, no `+`: the two differ only in their WHERE line; keep them in step)
_MESSAGE_ATTEMPTS = text(
    "SELECT a.id, a.job_id, a.endpoint_id, j.message_id, a.attempt_number, a.started_at,"
    " a.finished_at, a.status_code, a.latency_ms, a.error_class, a.response_excerpt,"
    " a.response_headers_safe"
    " FROM delivery_attempts a"
    " JOIN delivery_jobs j ON j.tenant_id = a.tenant_id AND j.id = a.job_id"
    " WHERE j.message_id = :key"
    " AND (CAST(:status AS text) IS NULL"
    "  OR (:status = 'succeeded' AND a.finished_at IS NOT NULL AND a.error_class IS NULL)"
    "  OR (:status = 'failed' AND a.error_class IS NOT NULL))"
    " AND (CAST(:since AS timestamptz) IS NULL OR a.started_at >= :since)"
    " AND (CAST(:at AS timestamptz) IS NULL OR (a.started_at, a.id) < (:at, :id))"
    " ORDER BY a.started_at DESC, a.id DESC LIMIT :limit"
)
_ENDPOINT_ATTEMPTS = text(
    "SELECT a.id, a.job_id, a.endpoint_id, j.message_id, a.attempt_number, a.started_at,"
    " a.finished_at, a.status_code, a.latency_ms, a.error_class, a.response_excerpt,"
    " a.response_headers_safe"
    " FROM delivery_attempts a"
    " JOIN delivery_jobs j ON j.tenant_id = a.tenant_id AND j.id = a.job_id"
    " WHERE a.endpoint_id = :key"
    " AND (CAST(:status AS text) IS NULL"
    "  OR (:status = 'succeeded' AND a.finished_at IS NOT NULL AND a.error_class IS NULL)"
    "  OR (:status = 'failed' AND a.error_class IS NOT NULL))"
    " AND (CAST(:since AS timestamptz) IS NULL OR a.started_at >= :since)"
    " AND (CAST(:at AS timestamptz) IS NULL OR (a.started_at, a.id) < (:at, :id))"
    " ORDER BY a.started_at DESC, a.id DESC LIMIT :limit"
)


def _position(after: After) -> dict[str, Any]:
    return {"at": after[0], "id": after[1]} if after else {"at": None, "id": None}


class SqlLogRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def list_messages(
        self, application_id: str, where: MessageFilter, limit: int, after: After
    ) -> builtins.list[MessageSummary]:
        result = await self._conn.execute(
            _MESSAGES,
            {
                "app": application_id,
                "event_type": where.event_type,
                "status": where.status,
                "since": where.since,
                "until": where.until,
                "limit": limit,
                **_position(after),
            },
        )
        return [
            MessageSummary(r.id, r.event_type, r.created_at, r.body_size, r.status) for r in result
        ]

    async def get_message(self, application_id: str, message_id: str) -> MessageDetail | None:
        row = (
            await self._conn.execute(_MESSAGE, {"app": application_id, "id": message_id})
        ).first()
        if row is None:
            return None
        deliveries = await self._conn.execute(_DELIVERIES, {"id": message_id})
        body = bytes(row.body)
        return MessageDetail(
            MessageSummary(row.id, row.event_type, row.created_at, row.body_size, row.status),
            body,
            [
                Delivery(
                    d.endpoint_id,
                    d.job_id,
                    d.status,
                    d.attempt_count,
                    d.next_attempt_at,
                    d.last_error_class,
                )
                for d in deliveries
            ],
            SealedSecret(body, row.body_nonce, row.body_wrapped_key, row.body_key_id)
            if row.body_nonce is not None
            else None,
        )

    async def list_attempts(
        self,
        *,
        message_id: str | None = None,
        endpoint_id: str | None = None,
        status: AttemptStatus | None = None,
        since: datetime | None = None,
        limit: int,
        after: After,
    ) -> builtins.list[Attempt]:
        query, key = (
            (_MESSAGE_ATTEMPTS, message_id)
            if message_id is not None
            else (_ENDPOINT_ATTEMPTS, endpoint_id)
        )
        result = await self._conn.execute(
            query,
            {
                "key": key,
                "status": status,
                "since": since,
                "limit": limit,
                **_position(after),
            },
        )
        return [
            Attempt(
                **{
                    **r._mapping,
                    "response_headers_safe": (
                        json.loads(r.response_headers_safe)
                        if r.response_headers_safe is not None
                        else None
                    ),
                }
            )
            for r in result
        ]
