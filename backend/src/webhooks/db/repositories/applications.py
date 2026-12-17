"""Applications (FR-APP-01). Archived rows stay for history but no query here returns them."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.errors import ConflictError
from webhooks.domain.applications import APP_PREFIX, Application
from webhooks.domain.ports import After

_TAKEN = "An application with this external ID already exists."

# Fixed queries, chosen in code: SQL is never assembled from pieces (CLAUDE.md)
_BY_ID = text(
    "SELECT id, name, external_id, created_at, updated_at FROM applications"
    " WHERE id = :ref AND archived_at IS NULL"
)
_BY_EXTERNAL_ID = text(
    "SELECT id, name, external_id, created_at, updated_at FROM applications"
    " WHERE external_id = :ref AND archived_at IS NULL"
)
_FIRST = text(
    "SELECT id, name, external_id, created_at, updated_at FROM applications"
    " WHERE archived_at IS NULL ORDER BY created_at DESC, id DESC LIMIT :limit"
)
_AFTER = text(
    "SELECT id, name, external_id, created_at, updated_at FROM applications"
    " WHERE archived_at IS NULL AND (created_at, id) < (:at, :id)"
    " ORDER BY created_at DESC, id DESC LIMIT :limit"
)


def _app(row: Row[Any]) -> Application:
    return Application(row.id, row.name, row.external_id, row.created_at, row.updated_at)


class SqlApplicationRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, app: Application) -> None:
        try:
            await self._conn.execute(
                text(
                    "INSERT INTO applications (tenant_id, id, name, external_id, created_at,"
                    " updated_at) VALUES (current_setting('app.tenant_id'), :id, :name, :ext,"
                    " :at, :at)"
                ),
                {"id": app.id, "name": app.name, "ext": app.external_id, "at": app.created_at},
            )
        except IntegrityError as exc:  # applications_external_id_uq
            raise ConflictError(_TAKEN) from exc

    async def get(self, ref: str) -> Application | None:
        query = _BY_ID if ref.startswith(APP_PREFIX) else _BY_EXTERNAL_ID
        row = (await self._conn.execute(query, {"ref": ref})).first()
        return _app(row) if row else None

    async def list(self, limit: int, after: After) -> list[Application]:
        if after is None:
            result = await self._conn.execute(_FIRST, {"limit": limit})
        else:
            result = await self._conn.execute(
                _AFTER, {"limit": limit, "at": after[0], "id": after[1]}
            )
        return [_app(row) for row in result]

    async def update(
        self, app_id: str, *, name: str | None, external_id: str | None, set_external_id: bool
    ) -> None:
        try:
            await self._conn.execute(
                text(
                    "UPDATE applications SET name = COALESCE(:name, name),"
                    " external_id = CASE WHEN :set_ext THEN :ext ELSE external_id END,"
                    " updated_at = now() WHERE id = :id"
                ),
                {"id": app_id, "name": name, "ext": external_id, "set_ext": set_external_id},
            )
        except IntegrityError as exc:
            raise ConflictError(_TAKEN) from exc

    async def archive(self, app_id: str) -> None:
        await self._conn.execute(
            text("UPDATE applications SET archived_at = now() WHERE id = :id"), {"id": app_id}
        )

    async def set_endpoint_quota(self, app_id: str, quota: int) -> bool:
        """FR-END-07, operator only; False if no such application in this tenant."""
        result = await self._conn.execute(
            text(
                "UPDATE applications SET endpoint_quota = :quota"
                " WHERE tenant_id = current_setting('app.tenant_id') AND id = :id"
            ),  # explicit: the owner role running it may bypass RLS
            {"id": app_id, "quota": quota},
        )
        return result.rowcount == 1

    async def count_active(self) -> int:
        count = await self._conn.scalar(
            text("SELECT count(*) FROM applications WHERE archived_at IS NULL")
        )
        return int(count or 0)
