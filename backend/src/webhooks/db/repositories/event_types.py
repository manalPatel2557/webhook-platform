"""Event types (FR-APP-02, DB-02). The name is the key, so an archived name stays taken."""

import builtins
import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.errors import ConflictError
from webhooks.domain.event_types import EventType
from webhooks.domain.ports import After

# Fixed queries, chosen in code: SQL is never assembled from pieces (CLAUDE.md)
_FIRST = text(
    "SELECT name, description, archived_at, created_at, schema FROM event_types"
    " WHERE (:all OR archived_at IS NULL)"
    " ORDER BY created_at DESC, name DESC LIMIT :limit"
)
_AFTER = text(
    "SELECT name, description, archived_at, created_at, schema FROM event_types"
    " WHERE (:all OR archived_at IS NULL) AND (created_at, name) < (:at, :name)"
    " ORDER BY created_at DESC, name DESC LIMIT :limit"
)


def _json(schema: dict[str, object] | None) -> str | None:
    return None if schema is None else json.dumps(schema)


def _event_type(row: Row[Any]) -> EventType:
    return EventType(row.name, row.description, row.archived_at, row.created_at, row.schema)


class SqlEventTypeRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, event_type: EventType) -> tuple[EventType, bool]:
        row = (
            await self._conn.execute(
                text(
                    "INSERT INTO event_types (tenant_id, name, description, created_at, schema)"
                    " VALUES (current_setting('app.tenant_id'), :name, :description, :at,"
                    " CAST(:schema AS jsonb))"
                    " ON CONFLICT (tenant_id, name) DO UPDATE SET"
                    " archived_at = NULL, description = EXCLUDED.description,"
                    " schema = EXCLUDED.schema"
                    " WHERE event_types.archived_at IS NOT NULL"
                    " RETURNING name, description, archived_at, created_at, schema,"
                    " (xmax <> 0) AS restored"
                ),
                {
                    "name": event_type.name,
                    "description": event_type.description,
                    "at": event_type.created_at,
                    "schema": _json(event_type.schema),
                },
            )
        ).first()
        if row is None:
            raise ConflictError("An event type with this name already exists.")
        return _event_type(row), bool(row.restored)

    async def list(self, limit: int, after: After, include_archived: bool) -> list[EventType]:
        if after is None:
            result = await self._conn.execute(_FIRST, {"limit": limit, "all": include_archived})
        else:
            result = await self._conn.execute(
                _AFTER,
                {"limit": limit, "all": include_archived, "at": after[0], "name": after[1]},
            )
        return [_event_type(row) for row in result]

    async def update(
        self,
        name: str,
        *,
        description: str | None,
        set_description: bool,
        schema: dict[str, object] | None = None,
        set_schema: bool = False,
    ) -> EventType | None:
        row = (
            await self._conn.execute(
                text(
                    "UPDATE event_types SET"
                    " description = CASE WHEN :set_desc THEN :description ELSE description END,"
                    " schema = CASE WHEN :set_schema THEN CAST(:schema AS jsonb) ELSE schema END"
                    " WHERE name = :name AND archived_at IS NULL"
                    " RETURNING name, description, archived_at, created_at, schema"
                ),
                {
                    "name": name,
                    "description": description,
                    "set_desc": set_description,
                    "schema": _json(schema),
                    "set_schema": set_schema,
                },
            )
        ).first()
        return _event_type(row) if row else None

    async def get_active(self, name: str) -> EventType | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT name, description, archived_at, created_at, schema FROM event_types"
                    " WHERE name = :name AND archived_at IS NULL"
                ),
                {"name": name},
            )
        ).first()
        return _event_type(row) if row else None

    async def archive(self, name: str) -> bool:
        result = await self._conn.execute(
            text(
                "UPDATE event_types SET archived_at = now()"
                " WHERE name = :name AND archived_at IS NULL RETURNING name"
            ),
            {"name": name},
        )
        return result.first() is not None

    async def unknown(self, names: builtins.list[str]) -> builtins.list[str]:
        result = await self._conn.execute(
            text(
                "SELECT n FROM unnest(CAST(:names AS text[])) AS n WHERE NOT EXISTS"
                " (SELECT 1 FROM event_types e WHERE e.name = n AND e.archived_at IS NULL)"
                " ORDER BY n"
            ),
            {"names": names},
        )
        return list(result.scalars())
