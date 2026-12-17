"""The ingestion transaction (design C.5.5, DB-03): idempotency key, message, jobs."""

import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.ids import new_id
from webhooks.domain.messages import Accepted, IdempotencyRecord
from webhooks.domain.secrets import SealedSecret

# A live key makes this return no row; an expired key is taken over in the same statement.
# A concurrent request with the same key waits here on the primary key until the first commits.
_CLAIM = text(
    "INSERT INTO idempotency_records (tenant_id, idempotency_key, fingerprint, message_id,"
    " response, created_at, expires_at) VALUES (current_setting('app.tenant_id'), :key,"
    " :fingerprint, :message_id, CAST(:response AS jsonb), :now, :expires_at)"
    " ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET fingerprint = EXCLUDED.fingerprint,"
    " message_id = EXCLUDED.message_id, response = EXCLUDED.response,"
    " created_at = EXCLUDED.created_at, expires_at = EXCLUDED.expires_at"
    " WHERE idempotency_records.expires_at < EXCLUDED.created_at RETURNING message_id"
)


class SqlIngestionRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def claim_idempotency_key(
        self, key: str, fingerprint: bytes, response: Accepted, expires_at: datetime
    ) -> bool:
        stored = {
            "id": response.id,
            "event_type": response.event_type,
            "created_at": response.created_at.isoformat(),
            "endpoints_matched": response.endpoints_matched,
        }
        claimed = await self._conn.scalar(
            _CLAIM,
            {
                "key": key,
                "fingerprint": fingerprint,
                "message_id": response.id,
                "response": json.dumps(stored),
                "now": response.created_at,
                "expires_at": expires_at,
            },
        )
        return claimed is not None

    async def read_idempotency(self, key: str) -> IdempotencyRecord | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT fingerprint, response FROM idempotency_records"
                    " WHERE idempotency_key = :key"
                ),
                {"key": key},
            )
        ).first()
        if row is None:
            return None
        r = row.response
        return IdempotencyRecord(
            row.fingerprint,
            Accepted(
                r["id"],
                r["event_type"],
                datetime.fromisoformat(r["created_at"]),
                r["endpoints_matched"],
            ),
        )

    async def add_message(
        self,
        application_id: str,
        accepted: Accepted,
        body: bytes,
        sealed: SealedSecret | None,
        ordering_key: str | None = None,
    ) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
                " body_size, ordering_key, created_at, body_nonce, body_wrapped_key, body_key_id)"
                " VALUES (current_setting('app.tenant_id'), :id, :app, :event_type, :body,"
                " :size, :ordering_key, :at, :nonce, :wrapped, :key_id)"
            ),
            {
                "id": accepted.id,
                "app": application_id,
                "event_type": accepted.event_type,
                "body": sealed.ciphertext if sealed else body,
                "size": len(body),  # the plaintext size (FR-LOG-06), sealed or not
                "ordering_key": ordering_key,
                "at": accepted.created_at,
                "nonce": sealed.nonce if sealed else None,
                "wrapped": sealed.wrapped_data_key if sealed else None,
                "key_id": sealed.data_key_id if sealed else None,
            },
        )

    async def add_jobs(
        self,
        message_id: str,
        endpoint_ids: list[str],
        due_at: datetime,
        ordering_key: str | None = None,
    ) -> None:
        if not endpoint_ids:
            return
        await self._conn.execute(
            text(
                "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
                " ordering_key, next_attempt_at) SELECT current_setting('app.tenant_id'), j.id,"
                " :message, j.endpoint_id, 'pending', :ordering_key, :due"
                " FROM unnest(CAST(:ids AS text[]), CAST(:endpoints AS text[]))"
                " AS j(id, endpoint_id)"
            ),
            {
                "message": message_id,
                "ids": [new_id("job") for _ in endpoint_ids],
                "endpoints": endpoint_ids,
                "ordering_key": ordering_key,
                "due": due_at,
            },
        )
