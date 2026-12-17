"""Bulk replay tasks (FR-LOG-04): the API adds them, the worker works through them in pages.

A page takes, for the task's endpoint, the newest job of each message whose status is one of
the task's statuses, created between `since` and the task's own creation (so jobs the replay
itself creates are never replayed again), after the cursor, oldest first. It adds a pending
replay job for each and moves the cursor, in one transaction.
"""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.ids import new_id
from webhooks.domain.logs import ReplayPage, ReplayPageItem, ReplayTask
from webhooks.domain.messages import JobSpec
from webhooks.domain.secrets import SealedSecret
from webhooks.domain.transform import TransformError, build_transformed_envelope

_PEEK_TASK = text(
    "SELECT t.id, t.endpoint_id, t.since, t.statuses, t.created_at, t.cursor_at, t.cursor_id,"
    " e.enabled AND e.deleted_at IS NULL AS usable, e.transform, tn.encrypt_payloads"
    " FROM replay_tasks t"
    " JOIN endpoints e ON e.tenant_id = t.tenant_id AND e.id = t.endpoint_id"
    " JOIN tenants tn ON tn.id = t.tenant_id"
    " WHERE t.status IN ('pending', 'running')"
    " ORDER BY t.created_at, t.id LIMIT 1"
)

_LOCK_TASK = text(
    "SELECT t.id, t.endpoint_id, t.since, t.statuses, t.created_at, t.cursor_at, t.cursor_id,"
    " e.enabled AND e.deleted_at IS NULL AS usable, e.transform"
    " FROM replay_tasks t JOIN endpoints e"
    "  ON e.tenant_id = t.tenant_id AND e.id = t.endpoint_id"
    " WHERE t.status IN ('pending', 'running')"
    " ORDER BY t.created_at, t.id LIMIT 1 FOR UPDATE OF t SKIP LOCKED"
)

_PAGE = text(
    "SELECT j.id, j.message_id, j.created_at, j.ordering_key,"
    " m.event_type, m.created_at AS msg_created_at, m.body AS msg_body,"
    " m.body_nonce AS msg_nonce, m.body_wrapped_key AS msg_wrapped_key,"
    " m.body_key_id AS msg_key_id"
    " FROM delivery_jobs j"
    " JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id"
    " WHERE j.endpoint_id = :endpoint AND j.status = ANY(CAST(:statuses AS text[]))"
    " AND j.created_at >= :since AND j.created_at < :until"
    " AND (CAST(:cursor_at AS timestamptz) IS NULL"
    "  OR (j.created_at, j.id) > (CAST(:cursor_at AS timestamptz), CAST(:cursor_id AS text)))"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs n WHERE n.tenant_id = j.tenant_id"
    "  AND n.endpoint_id = j.endpoint_id AND n.message_id = j.message_id"
    "  AND (n.created_at, n.id) > (j.created_at, j.id))"
    " ORDER BY j.created_at, j.id LIMIT :limit"
)

_INSERT_PLAIN = text(
    "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
    " replay_of_job_id, ordering_key)"
    " SELECT current_setting('app.tenant_id'), r.id,"
    " r.message_id, :endpoint, 'pending', r.replay_of, r.ordering_key"
    " FROM unnest(CAST(:ids AS text[]), CAST(:messages AS text[]),"
    " CAST(:replay_of AS text[]), CAST(:ordering_keys AS text[]))"
    " AS r(id, message_id, replay_of, ordering_key)"
)

_INSERT_WITH_BODY = text(
    "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
    " finished_at, last_error_class, replay_of_job_id, ordering_key,"
    " body, body_size, body_nonce, body_wrapped_key, body_key_id)"
    " SELECT current_setting('app.tenant_id'), r.id, r.message_id, :endpoint, r.status,"
    " CASE WHEN r.status = 'dead' THEN now() ELSE NULL END,"
    " r.error_class, r.replay_of, r.ordering_key,"
    " r.body, r.body_size, r.nonce, r.wrapped_key, r.key_id"
    " FROM unnest(CAST(:ids AS text[]), CAST(:messages AS text[]), CAST(:statuses AS text[]),"
    " CAST(:error_classes AS text[]), CAST(:replay_of AS text[]), CAST(:ordering_keys AS text[]),"
    " CAST(:bodies AS bytea[]), CAST(:body_sizes AS integer[]), CAST(:nonces AS bytea[]),"
    " CAST(:wrapped_keys AS bytea[]), CAST(:key_ids AS text[]))"
    " AS r(id, message_id, status, error_class, replay_of, ordering_key,"
    " body, body_size, nonce, wrapped_key, key_id)"
)


class SqlReplayTaskRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, task: ReplayTask, created_by: str) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO replay_tasks (tenant_id, id, endpoint_id, since, statuses,"
                " created_by, created_at) VALUES (current_setting('app.tenant_id'), :id,"
                " :endpoint, :since, :statuses, :by, :at)"
            ),
            {
                "id": task.id,
                "endpoint": task.endpoint_id,
                "since": task.since,
                "statuses": task.statuses,
                "by": created_by,
                "at": task.created_at,
            },
        )

    async def get(self, task_id: str) -> ReplayTask | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT id, endpoint_id, since, statuses, status, replayed, created_at,"
                    " finished_at FROM replay_tasks WHERE id = :id"
                ),
                {"id": task_id},
            )
        ).first()
        return _task(row) if row else None

    async def peek_page(self, limit: int) -> ReplayPage | None:
        task = (await self._conn.execute(_PEEK_TASK)).first()
        if task is None or not task.usable or task.transform is None:
            return None
        rows = (
            await self._conn.execute(
                _PAGE,
                {
                    "endpoint": task.endpoint_id,
                    "statuses": task.statuses,
                    "since": task.since,
                    "until": task.created_at,
                    "cursor_at": task.cursor_at,
                    "cursor_id": task.cursor_id,
                    "limit": limit,
                },
            )
        ).all()
        items = [
            ReplayPageItem(
                r.id,
                r.message_id,
                r.event_type,
                r.msg_created_at,
                bytes(r.msg_body),
                SealedSecret(
                    bytes(r.msg_body), bytes(r.msg_nonce), bytes(r.msg_wrapped_key), r.msg_key_id
                )
                if r.msg_nonce is not None
                else None,
            )
            for r in rows
        ]
        return ReplayPage(
            task.id,
            task.endpoint_id,
            task.cursor_at,
            task.cursor_id,
            dict(task.transform),
            bool(task.encrypt_payloads),
            items,
        )

    async def run_page(
        self,
        limit: int,
        specs: dict[str, JobSpec] | None = None,
        expected_cursor: tuple[str, datetime | None, str | None] | None = None,
    ) -> int | None:
        """One page of the tenant's oldest open task: jobs replayed, None if no open task."""
        task = (await self._conn.execute(_LOCK_TASK)).first()
        if task is None:
            return None
        if not task.usable:  # disabled or deleted since: nothing can be sent (FR-END-09)
            await self._finish(task.id, "failed")
            return 0
        if expected_cursor is not None and (task.id, task.cursor_at, task.cursor_id) != (
            expected_cursor
        ):
            specs = None
        rows = (
            await self._conn.execute(
                _PAGE,
                {
                    "endpoint": task.endpoint_id,
                    "statuses": task.statuses,
                    "since": task.since,
                    "until": task.created_at,
                    "cursor_at": task.cursor_at,
                    "cursor_id": task.cursor_id,
                    "limit": limit,
                },
            )
        ).all()
        if rows:
            if task.transform is None:
                await self._conn.execute(
                    _INSERT_PLAIN,
                    {
                        "endpoint": task.endpoint_id,
                        "ids": [new_id("job") for _ in rows],
                        "messages": [r.message_id for r in rows],
                        "replay_of": [r.id for r in rows],
                        "ordering_keys": [r.ordering_key for r in rows],
                    },
                )
            else:
                built = [_resolve_spec(r, dict(task.transform), specs) for r in rows]
                await self._conn.execute(
                    _INSERT_WITH_BODY,
                    {
                        "endpoint": task.endpoint_id,
                        "ids": [s.id for s in built],
                        "messages": [r.message_id for r in rows],
                        "statuses": ["dead" if s.failed_error_class else "pending" for s in built],
                        "error_classes": [s.failed_error_class for s in built],
                        "replay_of": [r.id for r in rows],
                        "ordering_keys": [r.ordering_key for r in rows],
                        "bodies": [s.sealed.ciphertext if s.sealed else s.body for s in built],
                        "body_sizes": [s.body_size for s in built],
                        "nonces": [s.sealed.nonce if s.sealed else None for s in built],
                        "wrapped_keys": [
                            s.sealed.wrapped_data_key if s.sealed else None for s in built
                        ],
                        "key_ids": [s.sealed.data_key_id if s.sealed else None for s in built],
                    },
                )
            last = rows[-1]
            await self._conn.execute(
                text(
                    "UPDATE replay_tasks SET status = 'running', cursor_at = :at,"
                    " cursor_id = :job, replayed = replayed + :n, updated_at = now()"
                    " WHERE id = :id"
                ),
                {"id": task.id, "at": last.created_at, "job": last.id, "n": len(rows)},
            )
        if len(rows) < limit:
            await self._finish(task.id, "done")
        return len(rows)

    async def _finish(self, task_id: str, status: str) -> None:
        await self._conn.execute(
            text(
                "UPDATE replay_tasks SET status = :status, finished_at = now(), updated_at = now()"
                " WHERE id = :id"
            ),
            {"id": task_id, "status": status},
        )


def _resolve_spec(
    row: Row[Any],
    transform: dict[str, object],
    specs: dict[str, JobSpec] | None,
) -> JobSpec:
    if specs is not None and row.id in specs:
        return specs[row.id]
    job_id = new_id("job")
    if row.msg_nonce is not None:
        return JobSpec(job_id, "", failed_error_class="transform_error")
    envelope = json.loads(bytes(row.msg_body), parse_float=Decimal)
    try:
        body = build_transformed_envelope(
            row.event_type, row.msg_created_at, transform, envelope["data"]
        )
    except TransformError:
        return JobSpec(job_id, "", failed_error_class="transform_error")
    return JobSpec(job_id, "", body=body, body_size=len(body))


def _task(row: Row[Any]) -> ReplayTask:
    return ReplayTask(
        row.id,
        row.endpoint_id,
        row.since,
        list(row.statuses),
        row.status,
        row.replayed,
        row.created_at,
        row.finished_at,
    )
