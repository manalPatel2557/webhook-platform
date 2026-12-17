"""The worker's housekeeping SQL (C.5.8, DB-17, C.8.6 "Deleting"; DR-06, DR-08, DR-12).

Every statement except `tenants` and `purge_sessions` runs with a tenant in context, so RLS
confines it to that tenant. Deletes go in batches of 5,000 rows, oldest first, children
before parents, so no foreign key ever blocks and no statement holds locks for long.
"""

import base64
import builtins
from datetime import date

from sqlalchemy import TextClause, text
from sqlalchemy.ext.asyncio import AsyncConnection

# Retention: a finished job goes once its message is past retention and its attempts'
# partitions are gone; a message once it has no jobs (its idempotency record cascades).
_OLD_JOBS = text(
    "DELETE FROM delivery_jobs WHERE (tenant_id, id) IN ("
    " SELECT j.tenant_id, j.id FROM delivery_jobs j"
    " JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id"
    " WHERE m.created_at < now() - make_interval(days => :days) AND j.finished_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM delivery_attempts a"
    "  WHERE a.tenant_id = j.tenant_id AND a.job_id = j.id)"
    " ORDER BY m.created_at LIMIT 5000)"
)
_OLD_MESSAGES = text(
    "DELETE FROM messages WHERE (tenant_id, id) IN ("
    " SELECT m.tenant_id, m.id FROM messages m"
    " WHERE m.created_at < now() - make_interval(days => :days)"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs j"
    "  WHERE j.tenant_id = m.tenant_id AND j.message_id = m.id)"
    " ORDER BY m.created_at LIMIT 5000)"
)
_OLD_ARCHIVED_JOBS = text(
    "DELETE FROM delivery_jobs WHERE (tenant_id, id) IN ("
    " SELECT j.tenant_id, j.id FROM delivery_jobs j"
    " JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id"
    " JOIN archived_days a ON a.tenant_id = m.tenant_id"
    "  AND a.archive_date = (m.created_at AT TIME ZONE 'UTC')::date"
    " WHERE m.created_at < now() - make_interval(days => :days) AND j.finished_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM delivery_attempts att"
    "  WHERE att.tenant_id = j.tenant_id AND att.job_id = j.id)"
    " ORDER BY m.created_at LIMIT 5000)"
)
_OLD_ARCHIVED_MESSAGES = text(
    "DELETE FROM messages WHERE (tenant_id, id) IN ("
    " SELECT m.tenant_id, m.id FROM messages m"
    " JOIN archived_days a ON a.tenant_id = m.tenant_id"
    "  AND a.archive_date = (m.created_at AT TIME ZONE 'UTC')::date"
    " WHERE m.created_at < now() - make_interval(days => :days)"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs j"
    "  WHERE j.tenant_id = m.tenant_id AND j.message_id = m.id)"
    " ORDER BY m.created_at LIMIT 5000)"
)
# Soft-deleted resources (C.8.6): an endpoint that is deleted, or belongs to an archived
# application, loses its secrets once nothing of it is in flight, and goes itself (filters
# and secrets cascade) once retention has removed its jobs; an archived application goes
# once it has no endpoints and no messages.
_GONE_SECRETS = text(
    "DELETE FROM endpoint_secrets s WHERE EXISTS ("
    " SELECT 1 FROM endpoints e LEFT JOIN applications a"
    "  ON a.tenant_id = e.tenant_id AND a.id = e.application_id"
    " WHERE e.tenant_id = s.tenant_id AND e.id = s.endpoint_id"
    " AND (e.deleted_at IS NOT NULL OR a.archived_at IS NOT NULL))"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs j WHERE j.tenant_id = s.tenant_id"
    "  AND j.endpoint_id = s.endpoint_id AND j.status = 'in_flight')"
)
# FR-SEC-02: a rotated-out version is destroyed once its overlap has ended (sequence d)
_EXPIRED_SECRETS = text(
    "DELETE FROM endpoint_secrets WHERE valid_until IS NOT NULL AND valid_until < now()"
)
_GONE_ENDPOINTS = text(
    "DELETE FROM endpoints e USING applications a"
    " WHERE a.tenant_id = e.tenant_id AND a.id = e.application_id"
    " AND (e.deleted_at IS NOT NULL OR a.archived_at IS NOT NULL)"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs j"
    "  WHERE j.tenant_id = e.tenant_id AND j.endpoint_id = e.id)"
)
_GONE_APPLICATIONS = text(
    "DELETE FROM applications a WHERE a.archived_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM endpoints e"
    "  WHERE e.tenant_id = a.tenant_id AND e.application_id = a.id)"
    " AND NOT EXISTS (SELECT 1 FROM messages m"
    "  WHERE m.tenant_id = a.tenant_id AND m.application_id = a.id)"
)
# Tenant deletion (DB-17), children first; the tenant row and audit_events stay. A job being
# sent stays until its sender records the result, and so does everything it refers to.
_TENANT_ROWS = [
    text(
        "DELETE FROM job_outbox WHERE (tenant_id, seq) IN ("
        " SELECT tenant_id, seq FROM job_outbox LIMIT 5000)"
    ),
    text(
        "DELETE FROM delivery_attempts WHERE (tenant_id, id, started_at) IN ("
        " SELECT a.tenant_id, a.id, a.started_at FROM delivery_attempts a"
        " WHERE NOT EXISTS (SELECT 1 FROM delivery_jobs j"
        "  WHERE j.tenant_id = a.tenant_id AND j.id = a.job_id AND j.status = 'in_flight')"
        " LIMIT 5000)"
    ),
    text(
        "DELETE FROM delivery_jobs WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM delivery_jobs WHERE status <> 'in_flight' LIMIT 5000)"
    ),
    text(
        "DELETE FROM idempotency_records WHERE (tenant_id, idempotency_key) IN ("
        " SELECT tenant_id, idempotency_key FROM idempotency_records LIMIT 5000)"
    ),
    text(
        "DELETE FROM messages WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM messages m WHERE NOT EXISTS (SELECT 1 FROM delivery_jobs j"
        "  WHERE j.tenant_id = m.tenant_id AND j.message_id = m.id) LIMIT 5000)"
    ),
    text(  # filters and secrets cascade
        "DELETE FROM endpoints WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM endpoints e WHERE NOT EXISTS (SELECT 1 FROM delivery_jobs j"
        "  WHERE j.tenant_id = e.tenant_id AND j.endpoint_id = e.id) LIMIT 5000)"
    ),
    text(
        "DELETE FROM inbound_sources WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM inbound_sources LIMIT 5000)"
    ),
    text(
        "DELETE FROM applications WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM applications a"
        " WHERE NOT EXISTS (SELECT 1 FROM endpoints e"
        "  WHERE e.tenant_id = a.tenant_id AND e.application_id = a.id)"
        " AND NOT EXISTS (SELECT 1 FROM messages m"
        "  WHERE m.tenant_id = a.tenant_id AND m.application_id = a.id) LIMIT 5000)"
    ),
    text(
        "DELETE FROM event_types WHERE (tenant_id, name) IN ("
        " SELECT tenant_id, name FROM event_types LIMIT 5000)"
    ),
    text(
        "DELETE FROM api_keys WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM api_keys LIMIT 5000)"
    ),
    text(
        "DELETE FROM invitations WHERE (tenant_id, id) IN ("
        " SELECT tenant_id, id FROM invitations LIMIT 5000)"
    ),
    text(
        "DELETE FROM memberships WHERE (tenant_id, user_id) IN ("
        " SELECT tenant_id, user_id FROM memberships LIMIT 5000)"
    ),
    text(
        "DELETE FROM daily_usage WHERE (tenant_id, usage_date) IN ("
        " SELECT tenant_id, usage_date FROM daily_usage LIMIT 5000)"
    ),
    text(
        "DELETE FROM archived_days WHERE (tenant_id, archive_date) IN ("
        " SELECT tenant_id, archive_date FROM archived_days LIMIT 5000)"
    ),
]


class SqlMaintenanceRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def _count(self, statement: TextClause, params: dict[str, int] | None = None) -> int:
        result = await self._conn.execute(statement, params or {})
        return result.rowcount

    async def tenants(self) -> builtins.list[tuple[str, str]]:
        result = await self._conn.execute(
            text("SELECT id, status FROM tenants WHERE status <> 'deleted' ORDER BY id")
        )
        return [(row.id, row.status) for row in result]

    async def purge_sessions(self) -> int:
        purged: int = await self._conn.scalar(text("SELECT lookup.purge_sessions()"))
        refresh: int = await self._conn.scalar(text("SELECT lookup.purge_refresh_tokens()"))
        return purged + refresh

    async def chore_tenants(self) -> builtins.list[str]:
        result = await self._conn.execute(text("SELECT tenant_id FROM lookup.chore_tenants()"))
        return list(result.scalars())

    async def purge_idempotency(self) -> int:
        return await self._count(
            text(
                "DELETE FROM idempotency_records WHERE (tenant_id, idempotency_key) IN ("
                " SELECT tenant_id, idempotency_key FROM idempotency_records"
                " WHERE expires_at < now() LIMIT 5000)"
            )
        )

    async def unarchived_days_before(self, days: int) -> builtins.list[date]:
        result = await self._conn.execute(
            text(
                "SELECT DISTINCT (m.created_at AT TIME ZONE 'UTC')::date AS day"
                " FROM messages m"
                # whole days only: a day still partly inside retention must not be marked archived
                " WHERE (m.created_at AT TIME ZONE 'UTC')::date"
                "  < ((now() - make_interval(days => :days)) AT TIME ZONE 'UTC')::date"
                " AND NOT EXISTS ("
                "  SELECT 1 FROM archived_days a WHERE a.tenant_id = m.tenant_id"
                "   AND a.archive_date = (m.created_at AT TIME ZONE 'UTC')::date)"
                " ORDER BY day LIMIT 30"
            ),
            {"days": days},
        )
        return list(result.scalars())

    async def export_day(self, archive_date: date) -> builtins.list[dict[str, object]]:
        msgs = (
            await self._conn.execute(
                text(
                    "SELECT id, application_id, event_type, body, body_nonce, body_wrapped_key,"
                    " body_key_id, ordering_key, created_at FROM messages"
                    " WHERE (created_at AT TIME ZONE 'UTC')::date = :day ORDER BY created_at, id"
                ),
                {"day": archive_date},
            )
        ).all()
        return [
            {
                "id": m.id,
                "application_id": m.application_id,
                "event_type": m.event_type,
                "body_b64": base64.b64encode(bytes(m.body)).decode(),
                "body_nonce_b64": (
                    base64.b64encode(bytes(m.body_nonce)).decode() if m.body_nonce else None
                ),
                "body_wrapped_key_b64": (
                    base64.b64encode(bytes(m.body_wrapped_key)).decode()
                    if m.body_wrapped_key
                    else None
                ),
                "body_key_id": m.body_key_id,
                "ordering_key": m.ordering_key,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]

    async def mark_day_archived(
        self, archive_date: date, object_key: str, message_count: int, sha256_hex: str
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO archived_days (tenant_id, archive_date, object_key,"
                " message_count, sha256_hex)"
                " VALUES (current_setting('app.tenant_id'), :day, :key, :cnt, :sha)"
                " ON CONFLICT (tenant_id, archive_date) DO UPDATE"
                " SET object_key = EXCLUDED.object_key, message_count = EXCLUDED.message_count,"
                " sha256_hex = EXCLUDED.sha256_hex, archived_at = now()"
            ),
            {"day": archive_date, "key": object_key, "cnt": message_count, "sha": sha256_hex},
        )

    async def purge_retention(self, days: int, *, only_archived: bool = False) -> int:
        jobs_sql = _OLD_ARCHIVED_JOBS if only_archived else _OLD_JOBS
        msgs_sql = _OLD_ARCHIVED_MESSAGES if only_archived else _OLD_MESSAGES
        jobs = await self._count(jobs_sql, {"days": days})
        return jobs + await self._count(msgs_sql, {"days": days})

    async def remove_deleted_resources(self) -> int:
        removed = await self._count(_GONE_SECRETS)
        removed += await self._count(_EXPIRED_SECRETS)
        removed += await self._count(_GONE_ENDPOINTS)
        return removed + await self._count(_GONE_APPLICATIONS)

    async def purge_tenant(self) -> int:
        for statement in _TENANT_ROWS:
            if deleted := await self._count(statement):
                return deleted
        return 0

    async def finish_tenant_deletion(self, tenant_id: str) -> None:
        await self._conn.execute(
            text(
                "UPDATE tenants SET name = NULL, status = 'deleted'"
                " WHERE id = :id AND status = 'deleting'"
                " AND NOT EXISTS (SELECT 1 FROM delivery_jobs)"  # a send still in flight
            ),
            {"id": tenant_id},
        )
