"""Endpoints and their filters (FR-END-01 to 03, 09). Deleted rows stay for history."""

import builtins
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.endpoints import DELETED, Endpoint
from webhooks.domain.ports import After
from webhooks.domain.secrets import SealedSecret, SigningVersion

# Fixed queries, chosen in code: SQL is never assembled from pieces (CLAUDE.md)
_GET = text(
    "SELECT e.*, ARRAY(SELECT f.pattern FROM endpoint_filters f WHERE f.endpoint_id = e.id"
    " ORDER BY f.pattern) AS filters, (SELECT json_agg(json_build_object('version', s.version,"
    " 'scheme', s.scheme, 'valid_until', s.valid_until) ORDER BY s.version)"
    " FROM endpoint_secrets s WHERE s.endpoint_id = e.id) AS signing FROM endpoints e"
    " WHERE e.application_id = :app AND e.id = :id AND e.deleted_at IS NULL"
)
_FIRST = text(
    "SELECT e.*, ARRAY(SELECT f.pattern FROM endpoint_filters f WHERE f.endpoint_id = e.id"
    " ORDER BY f.pattern) AS filters, (SELECT json_agg(json_build_object('version', s.version,"
    " 'scheme', s.scheme, 'valid_until', s.valid_until) ORDER BY s.version)"
    " FROM endpoint_secrets s WHERE s.endpoint_id = e.id) AS signing FROM endpoints e"
    " WHERE e.application_id = :app AND e.deleted_at IS NULL"
    " ORDER BY e.created_at DESC, e.id DESC LIMIT :limit"
)
_AFTER = text(
    "SELECT e.*, ARRAY(SELECT f.pattern FROM endpoint_filters f WHERE f.endpoint_id = e.id"
    " ORDER BY f.pattern) AS filters, (SELECT json_agg(json_build_object('version', s.version,"
    " 'scheme', s.scheme, 'valid_until', s.valid_until) ORDER BY s.version)"
    " FROM endpoint_secrets s WHERE s.endpoint_id = e.id) AS signing FROM endpoints e"
    " WHERE e.application_id = :app AND e.deleted_at IS NULL AND (e.created_at, e.id) < (:at, :id)"
    " ORDER BY e.created_at DESC, e.id DESC LIMIT :limit"
)
_ENABLED = text(
    "SELECT e.*, ARRAY(SELECT f.pattern FROM endpoint_filters f WHERE f.endpoint_id = e.id"
    " ORDER BY f.pattern) AS filters, NULL AS signing FROM endpoints e"
    " WHERE e.application_id = :app AND e.enabled AND e.deleted_at IS NULL"
)
_ADD_FILTERS = text(
    "INSERT INTO endpoint_filters (tenant_id, endpoint_id, pattern)"
    " SELECT current_setting('app.tenant_id'), :id, unnest(CAST(:patterns AS text[]))"
)


def _endpoint(row: Row[Any]) -> Endpoint:
    return Endpoint(
        id=row.id,
        application_id=row.application_id,
        url=row.url,
        description=row.description,
        filters=list(row.filters),
        enabled=row.enabled,
        disabled_reason=row.disabled_reason,
        disabled_at=row.disabled_at,
        last_success_at=row.last_success_at,
        throttled_until=row.gate_not_before,
        created_at=row.created_at,
        updated_at=row.updated_at,
        # shortcut: lists every stored version; V1.0 never sets valid_until (rotation is V1.1)
        signing=[
            SigningVersion(
                s["version"],
                s["scheme"],
                datetime.fromisoformat(s["valid_until"]) if s["valid_until"] else None,
            )
            for s in row.signing or []
        ],
        max_in_flight=row.max_in_flight,
        rate_limit=row.rate_limit,
        header_names=list(row.header_names),
        ordered=row.ordered,
        transform=row.transform,
        kind=row.kind,
    )


def _sealed_headers(headers: SealedSecret | None) -> dict[str, object]:
    return {
        "headers_ct": headers.ciphertext if headers else None,
        "headers_nonce": headers.nonce if headers else None,
        "headers_wrapped": headers.wrapped_data_key if headers else None,
        "headers_key_id": headers.data_key_id if headers else None,
    }


def _sealed_dest(dest: SealedSecret | None) -> dict[str, object]:
    return {
        "dest_ct": dest.ciphertext if dest else None,
        "dest_nonce": dest.nonce if dest else None,
        "dest_wrapped": dest.wrapped_data_key if dest else None,
        "dest_key_id": dest.data_key_id if dest else None,
    }


class SqlEndpointRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(
        self,
        endpoint: Endpoint,
        headers: SealedSecret | None = None,
        destination: SealedSecret | None = None,
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO endpoints (tenant_id, id, application_id, url, description,"
                " max_in_flight, rate_limit, ordered, transform, kind, created_at, updated_at,"
                " header_names, headers_ciphertext, headers_nonce, headers_wrapped_key,"
                " headers_key_id, destination_ciphertext, destination_nonce,"
                " destination_wrapped_key, destination_key_id)"
                " VALUES (current_setting('app.tenant_id'), :id, :app, :url, :description,"
                " :max_in_flight, :rate_limit, :ordered, CAST(:transform AS jsonb), :kind,"
                " :at, :at, CAST(:names AS text[]), :headers_ct, :headers_nonce,"
                " :headers_wrapped, :headers_key_id, :dest_ct, :dest_nonce, :dest_wrapped,"
                " :dest_key_id)"
            ),
            {
                "names": endpoint.header_names,
                **_sealed_headers(headers),
                **_sealed_dest(destination),
                "id": endpoint.id,
                "max_in_flight": endpoint.max_in_flight,
                "rate_limit": endpoint.rate_limit,
                "ordered": endpoint.ordered,
                "transform": None if endpoint.transform is None else json.dumps(endpoint.transform),
                "kind": endpoint.kind,
                "app": endpoint.application_id,
                "url": endpoint.url,
                "description": endpoint.description,
                "at": endpoint.created_at,
            },
        )
        await self._conn.execute(_ADD_FILTERS, {"id": endpoint.id, "patterns": endpoint.filters})

    async def count_locked(self, application_id: str) -> tuple[int, int]:
        quota = await self._conn.scalar(
            text("SELECT endpoint_quota FROM applications WHERE id = :app FOR UPDATE"),
            {"app": application_id},
        )
        count = await self._conn.scalar(
            text(
                "SELECT count(*) FROM endpoints WHERE application_id = :app AND deleted_at IS NULL"
            ),
            {"app": application_id},
        )
        return int(count or 0), int(quota)

    async def count_tenant_active(self) -> int:
        count = await self._conn.scalar(
            text("SELECT count(*) FROM endpoints WHERE deleted_at IS NULL")
        )
        return int(count or 0)

    async def get(self, application_id: str, endpoint_id: str) -> Endpoint | None:
        row = (await self._conn.execute(_GET, {"app": application_id, "id": endpoint_id})).first()
        return _endpoint(row) if row else None

    async def list(self, application_id: str, limit: int, after: After) -> list[Endpoint]:
        if after is None:
            result = await self._conn.execute(_FIRST, {"app": application_id, "limit": limit})
        else:
            result = await self._conn.execute(
                _AFTER, {"app": application_id, "limit": limit, "at": after[0], "id": after[1]}
            )
        return [_endpoint(row) for row in result]

    async def update(
        self,
        endpoint_id: str,
        *,
        url: str | None,
        description: str | None,
        set_description: bool,
        filters: builtins.list[str] | None,
        max_in_flight: int | None = None,
        rate_limit: int | None = None,
        set_rate_limit: bool = False,
        headers: SealedSecret | None = None,
        header_names: builtins.list[str] | None = None,
        ordered: bool | None = None,
        transform: dict[str, Any] | None = None,
        set_transform: bool = False,
    ) -> None:
        await self._conn.execute(
            text(
                "UPDATE endpoints SET url = COALESCE(:url, url),"
                " description = CASE WHEN :set_desc THEN :description ELSE description END,"
                " max_in_flight = COALESCE(:max_in_flight, max_in_flight),"
                " rate_limit = CASE WHEN :set_rate THEN :rate_limit ELSE rate_limit END,"
                " ordered = COALESCE(:ordered, ordered),"
                " transform = CASE WHEN :set_transform THEN CAST(:transform AS jsonb)"
                " ELSE transform END,"
                " header_names = COALESCE(CAST(:names AS text[]), header_names),"
                " headers_ciphertext = CASE WHEN :set_headers THEN :headers_ct"
                " ELSE headers_ciphertext END,"
                " headers_nonce = CASE WHEN :set_headers THEN :headers_nonce"
                " ELSE headers_nonce END,"
                " headers_wrapped_key = CASE WHEN :set_headers THEN :headers_wrapped"
                " ELSE headers_wrapped_key END,"
                " headers_key_id = CASE WHEN :set_headers THEN :headers_key_id"
                " ELSE headers_key_id END,"
                " updated_at = now() WHERE id = :id"
            ),
            {
                "names": header_names,
                "set_headers": header_names is not None,
                **_sealed_headers(headers),
                "id": endpoint_id,
                "url": url,
                "description": description,
                "set_desc": set_description,
                "max_in_flight": max_in_flight,
                "rate_limit": rate_limit,
                "set_rate": set_rate_limit,
                "ordered": ordered,
                "transform": None if transform is None else json.dumps(transform),
                "set_transform": set_transform,
            },
        )
        if filters is not None:
            await self._conn.execute(
                text("DELETE FROM endpoint_filters WHERE endpoint_id = :id"), {"id": endpoint_id}
            )
            await self._conn.execute(_ADD_FILTERS, {"id": endpoint_id, "patterns": filters})

    async def enable(self, endpoint_id: str) -> None:
        await self._conn.execute(
            text(
                "UPDATE endpoints SET enabled = true, disabled_reason = NULL, disabled_at = NULL,"
                " gate_closed_at = NULL, gate_not_before = NULL, updated_at = now()"
                " WHERE id = :id"
            ),
            {"id": endpoint_id},
        )

    async def disable(self, endpoint_id: str, reason: str) -> None:
        # an already disabled endpoint keeps its first reason and time
        await self._conn.execute(
            text(
                "UPDATE endpoints SET enabled = false, disabled_reason = :reason,"
                " disabled_at = now(), updated_at = now() WHERE id = :id AND enabled"
            ),
            {"id": endpoint_id, "reason": reason},
        )

    async def delete(self, endpoint_id: str) -> None:
        await self._conn.execute(
            text(
                "UPDATE endpoints SET deleted_at = now(), enabled = false,"
                " disabled_reason = :reason, disabled_at = COALESCE(disabled_at, now()),"
                " updated_at = now() WHERE id = :id"
            ),
            {"id": endpoint_id, "reason": DELETED},
        )

    async def list_enabled(self, application_id: str) -> builtins.list[Endpoint]:
        result = await self._conn.execute(_ENABLED, {"app": application_id})
        return [_endpoint(row) for row in result]

    async def lock_for_record(self, endpoint_id: str) -> tuple[bool, datetime]:
        """RECORD 1: lock the endpoint first (DB-15); its enabled flag and the database time."""
        await self._conn.execute(text("SET LOCAL lock_timeout = '5s'"))  # then 55P03, retried
        row = (
            await self._conn.execute(
                text(
                    "SELECT enabled, now() AS now FROM endpoints WHERE id = :id FOR NO KEY UPDATE"
                ),
                {"id": endpoint_id},
            )
        ).one()
        return row.enabled, row.now

    async def record_success(self, endpoint_id: str, started_at: datetime) -> None:
        """RECORD 4a: only the probe, started at or after the pause, opens the gate (DB-05)."""
        await self._conn.execute(
            text(
                "UPDATE endpoints SET last_success_at = now(), updated_at = now(),"
                " consecutive_failures = 0, breaker_state = 'closed', breaker_open_until = NULL,"
                " gate_closed_at = CASE WHEN gate_not_before <= :started THEN NULL"
                "   ELSE gate_closed_at END,"
                " gate_not_before = CASE WHEN gate_not_before <= :started THEN NULL"
                "   ELSE gate_not_before END"
                " WHERE id = :id"
            ),
            {"id": endpoint_id, "started": started_at},
        )

    async def count_failure(self, endpoint_id: str, threshold: int, cooldown: timedelta) -> None:
        """RECORD 4d (FR-DEL-07): one more counting failure. The breaker opens at the threshold;
        a failed half-open probe reopens it for the cooldown. Already-open late failures do not
        extend the cooldown."""
        await self._conn.execute(
            text(
                "UPDATE endpoints SET consecutive_failures = consecutive_failures + 1,"
                " breaker_state = CASE WHEN breaker_state = 'half_open'"
                "   OR (breaker_state = 'closed' AND consecutive_failures + 1 >= :threshold)"
                "   THEN 'open' ELSE breaker_state END,"
                " breaker_open_until = CASE WHEN breaker_state = 'half_open'"
                "   OR (breaker_state = 'closed' AND consecutive_failures + 1 >= :threshold)"
                "   THEN now() + :cooldown ELSE breaker_open_until END,"
                " updated_at = now() WHERE id = :id"
            ),
            {"id": endpoint_id, "threshold": threshold, "cooldown": cooldown},
        )

    async def close_gate(self, endpoint_id: str, pause: timedelta) -> None:
        """RECORD 4b: a 429 pauses the endpoint; a later pause extends, never shortens it."""
        await self._conn.execute(
            text(
                "UPDATE endpoints SET gate_closed_at = COALESCE(gate_closed_at, now()),"
                " gate_not_before = GREATEST(COALESCE(gate_not_before, now()), now() + :pause),"
                " updated_at = now() WHERE id = :id"
            ),
            {"id": endpoint_id, "pause": pause},
        )

    async def disable_every(self, reason: str) -> builtins.list[str]:
        result = await self._conn.execute(
            text(
                "UPDATE endpoints SET enabled = false, disabled_reason = :reason,"
                " disabled_at = now(), updated_at = now() WHERE enabled RETURNING id"
            ),
            {"reason": reason},
        )  # RLS limits it to the tenant in context
        return list(result.scalars())

    async def disable_failing(self, reason: str) -> builtins.list[str]:
        result = await self._conn.execute(
            text(
                "UPDATE endpoints e SET enabled = false, disabled_reason = :reason,"
                " disabled_at = now(), updated_at = now()"
                " WHERE e.enabled AND e.deleted_at IS NULL"
                " AND COALESCE(e.last_success_at, e.created_at) < now() - interval '5 days'"
                " AND EXISTS (SELECT 1 FROM delivery_attempts a"
                "   WHERE a.tenant_id = e.tenant_id AND a.endpoint_id = e.id"
                "   AND a.started_at > now() - interval '1 day'"
                "   AND (a.error_class IS NOT NULL OR a.status_code NOT BETWEEN 200 AND 299))"
                " RETURNING e.id"
            ),
            {"reason": reason},
        )  # RLS limits it to the tenant in context
        return list(result.scalars())

    async def disable_all(self, application_id: str, reason: str) -> builtins.list[str]:
        result = await self._conn.execute(
            text(
                "UPDATE endpoints SET enabled = false, disabled_reason = :reason,"
                " disabled_at = now(), updated_at = now()"
                " WHERE application_id = :app AND enabled RETURNING id"
            ),
            {"app": application_id, "reason": reason},
        )
        return list(result.scalars())
