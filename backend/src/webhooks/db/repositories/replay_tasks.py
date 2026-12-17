"""Bulk replay tasks (FR-LOG-04): the API adds them, the worker works through them in pages.

A page takes, for the task's endpoint, the newest job of each message whose status is one of
the task's statuses, created between `since` and the task's own creation (so jobs the replay
itself creates are never replayed again), after the cursor, oldest first. It adds a pending
replay job for each and moves the cursor, in one transaction.
"""

from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.ids import new_id
from webhooks.domain.logs import ReplayTask

_PAGE = text(
    "SELECT j.id, j.message_id, j.created_at, j.ordering_key FROM delivery_jobs j"
    " WHERE j.endpoint_id = :endpoint AND j.status = ANY(CAST(:statuses AS text[]))"
    " AND j.created_at >= :since AND j.created_at < :until"
    " AND (CAST(:cursor_at AS timestamptz) IS NULL"
    "  OR (j.created_at, j.id) > (CAST(:cursor_at AS timestamptz), CAST(:cursor_id AS text)))"
    " AND NOT EXISTS (SELECT 1 FROM delivery_jobs n WHERE n.tenant_id = j.tenant_id"
    "  AND n.endpoint_id = j.endpoint_id AND n.message_id = j.message_id"
    "  AND (n.created_at, n.id) > (j.created_at, j.id))"
    " ORDER BY j.created_at, j.id LIMIT :limit"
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

    async def run_page(self, limit: int) -> int | None:
        """One page of the tenant's oldest open task: jobs replayed, None if no open task."""
        task = (
            await self._conn.execute(
                text(
                    "SELECT t.id, t.endpoint_id, t.since, t.statuses, t.created_at, t.cursor_at,"
                    " t.cursor_id, e.enabled AND e.deleted_at IS NULL AS usable"
                    " FROM replay_tasks t JOIN endpoints e"
                    "  ON e.tenant_id = t.tenant_id AND e.id = t.endpoint_id"
                    " WHERE t.status IN ('pending', 'running')"
                    " ORDER BY t.created_at, t.id LIMIT 1 FOR UPDATE OF t SKIP LOCKED"
                )
            )
        ).first()
        if task is None:
            return None
        if not task.usable:  # disabled or deleted since: nothing can be sent (FR-END-09)
            await self._finish(task.id, "failed")
            return 0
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
            await self._conn.execute(
                text(
                    "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
                    " replay_of_job_id, ordering_key)"
                    " SELECT current_setting('app.tenant_id'), r.id,"
                    " r.message_id, :endpoint, 'pending', r.replay_of, r.ordering_key"
                    " FROM unnest(CAST(:ids AS text[]), CAST(:messages AS text[]),"
                    " CAST(:replay_of AS text[]), CAST(:ordering_keys AS text[]))"
                    " AS r(id, message_id, replay_of, ordering_key)"
                ),
                {
                    "endpoint": task.endpoint_id,
                    "ids": [new_id("job") for _ in rows],
                    "messages": [r.message_id for r in rows],
                    "replay_of": [r.id for r in rows],
                    "ordering_keys": [r.ordering_key for r in rows],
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
