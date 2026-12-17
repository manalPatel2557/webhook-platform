"""Inbound webhook sources repository (FR-INB-01 to FR-INB-03)."""

from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.inbound import InboundSource, StoredInboundSource
from webhooks.domain.ports import After
from webhooks.domain.secrets import SealedSecret


def _source(row: Row[Any]) -> InboundSource:
    return InboundSource(
        id=row.id,
        application_id=row.application_id,
        name=row.name,
        event_type=row.event_type,
        scheme=row.scheme,
        header_name=row.header_name,
        encoding=row.encoding,
        enabled=row.enabled,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlInboundSourceRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, source: InboundSource, secret: SealedSecret) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO inbound_sources (tenant_id, id, application_id, name, event_type,"
                " scheme, header_name, encoding, ciphertext, nonce, wrapped_data_key,"
                " data_key_id, enabled, created_at, updated_at)"
                " VALUES (current_setting('app.tenant_id'), :id, :app, :name, :event_type,"
                " :scheme, :header_name, :encoding, :ct, :nonce, :wrapped, :key_id,"
                " :enabled, :at, :at)"
            ),
            {
                "id": source.id,
                "app": source.application_id,
                "name": source.name,
                "event_type": source.event_type,
                "scheme": source.scheme,
                "header_name": source.header_name,
                "encoding": source.encoding,
                "ct": secret.ciphertext,
                "nonce": secret.nonce,
                "wrapped": secret.wrapped_data_key,
                "key_id": secret.data_key_id,
                "enabled": source.enabled,
                "at": source.created_at,
            },
        )

    async def get(self, application_id: str, source_id: str) -> InboundSource | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT id, application_id, name, event_type, scheme, header_name, encoding,"
                    " enabled, created_at, updated_at FROM inbound_sources"
                    " WHERE application_id = :app AND id = :id"
                ),
                {"app": application_id, "id": source_id},
            )
        ).first()
        return _source(row) if row else None

    async def list(self, application_id: str, limit: int, after: After) -> list[InboundSource]:
        if after is None:
            result = await self._conn.execute(
                text(
                    "SELECT id, application_id, name, event_type, scheme, header_name, encoding,"
                    " enabled, created_at, updated_at FROM inbound_sources"
                    " WHERE application_id = :app ORDER BY created_at DESC, id DESC LIMIT :limit"
                ),
                {"app": application_id, "limit": limit},
            )
        else:
            result = await self._conn.execute(
                text(
                    "SELECT id, application_id, name, event_type, scheme, header_name, encoding,"
                    " enabled, created_at, updated_at FROM inbound_sources"
                    " WHERE application_id = :app AND (created_at, id) < (:at, :id)"
                    " ORDER BY created_at DESC, id DESC LIMIT :limit"
                ),
                {"app": application_id, "limit": limit, "at": after[0], "id": after[1]},
            )
        return [_source(row) for row in result]

    async def update(
        self,
        source_id: str,
        *,
        name: str | None = None,
        event_type: str | None = None,
        scheme: str | None = None,
        header_name: str | None = None,
        encoding: str | None = None,
        enabled: bool | None = None,
        secret: SealedSecret | None = None,
    ) -> None:
        await self._conn.execute(
            text(
                "UPDATE inbound_sources SET"
                " name = COALESCE(:name, name),"
                " event_type = COALESCE(:event_type, event_type),"
                " scheme = COALESCE(:scheme, scheme),"
                " header_name = CASE WHEN :scheme IS NOT NULL THEN :header_name"
                "   ELSE COALESCE(:header_name, header_name) END,"
                " encoding = CASE WHEN :scheme IS NOT NULL THEN :encoding"
                "   ELSE COALESCE(:encoding, encoding) END,"
                " enabled = COALESCE(:enabled, enabled),"
                " updated_at = now() WHERE id = :id"
            ),
            {
                "id": source_id,
                "name": name,
                "event_type": event_type,
                "scheme": scheme,
                "header_name": header_name,
                "encoding": encoding,
                "enabled": enabled,
            },
        )
        if secret is None:
            return
        # Write-only: webhook_app has no SELECT on the secret columns, so never read them here.
        await self._conn.execute(
            text(
                "UPDATE inbound_sources SET ciphertext = :ct, nonce = :nonce,"
                " wrapped_data_key = :wrapped, data_key_id = :key_id WHERE id = :id"
            ),
            {
                "id": source_id,
                "ct": secret.ciphertext,
                "nonce": secret.nonce,
                "wrapped": secret.wrapped_data_key,
                "key_id": secret.data_key_id,
            },
        )

    async def delete(self, source_id: str) -> bool:
        result = await self._conn.execute(
            text("DELETE FROM inbound_sources WHERE id = :id"), {"id": source_id}
        )
        return result.rowcount == 1

    async def lookup(self, source_id: str) -> tuple[StoredInboundSource, SealedSecret] | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT tenant_id, id, application_id, event_type, scheme, header_name,"
                    " encoding, ciphertext, nonce, wrapped_data_key, data_key_id, enabled"
                    " FROM lookup.lookup_inbound_source(:id)"
                ),
                {"id": source_id},
            )
        ).first()
        if row is None:
            return None
        source = StoredInboundSource(
            tenant_id=row.tenant_id,
            id=row.id,
            application_id=row.application_id,
            event_type=row.event_type,
            scheme=row.scheme,
            header_name=row.header_name,
            encoding=row.encoding,
            enabled=row.enabled,
        )
        sealed = SealedSecret(
            ciphertext=bytes(row.ciphertext),
            nonce=bytes(row.nonce),
            wrapped_data_key=bytes(row.wrapped_data_key),
            data_key_id=row.data_key_id,
        )
        return source, sealed
