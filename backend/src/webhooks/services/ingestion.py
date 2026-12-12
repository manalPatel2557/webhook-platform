"""Send a message: route 27 (FR-ING-01 to 06, design C.5.5).

One transaction claims the idempotency key, stores the message and creates one pending job
per enabled endpoint whose filters match, so the 202 means all of it is committed. The body
bytes are built once here and never rebuilt (DB-07).
"""

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    BadRequestError,
    IdempotencyConflictError,
    NotFoundError,
    PayloadTooLargeError,
    UnknownEventTypeError,
)
from webhooks.core.ids import new_id
from webhooks.domain.fingerprint import fingerprint
from webhooks.domain.messages import IDEMPOTENCY_TTL, MAX_BODY_BYTES, Accepted
from webhooks.domain.payload_envelope import build_envelope
from webhooks.domain.ports import UnitOfWork
from webhooks.domain.subscriptions import matches


class IngestionService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def send(
        self,
        tenant_id: str,
        app_ref: str,
        event_type: str,
        data: dict[str, object],
        idempotency_key: str | None,
    ) -> tuple[Accepted, bool]:
        """The 202 answer, and whether it is a replay of an earlier request with the key."""
        now = self._clock.now()
        try:
            body = build_envelope(event_type, now, data)
        except UnicodeEncodeError:
            raise BadRequestError("Strings must be valid Unicode: no lone surrogates.") from None
        if len(body) > MAX_BODY_BYTES:
            raise PayloadTooLargeError(f"The envelope is above {MAX_BODY_BYTES} bytes.")
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            if app is None:
                raise NotFoundError("Application not found.")
            if await repos.event_types.unknown([event_type]):
                raise UnknownEventTypeError(f"{event_type} is not a registered event type.")
            # read before the claim: the stored answer includes the match count
            endpoints = await repos.endpoints.list_enabled(app.id)
            matched = [e.id for e in endpoints if any(matches(f, event_type) for f in e.filters)]
            accepted = Accepted(new_id("msg"), event_type, now, len(matched))
            if idempotency_key is not None:
                digest = bytes.fromhex(fingerprint(app.id, event_type, data))
                if not await repos.ingestion.claim_idempotency_key(
                    idempotency_key, digest, accepted, now + IDEMPOTENCY_TTL
                ):
                    # a live record holds the key; nothing was written, so ending here is safe.
                    # The claim just saw it, and nothing deletes a live key.
                    record = await repos.ingestion.read_idempotency(idempotency_key)
                    assert record is not None
                    if record.fingerprint != digest:
                        raise IdempotencyConflictError(
                            "This Idempotency-Key was used for a different message."
                        )
                    return record.response, True
            await repos.ingestion.add_message(app.id, accepted, body)
            await repos.ingestion.add_jobs(accepted.id, matched, now)
        return accepted, False
