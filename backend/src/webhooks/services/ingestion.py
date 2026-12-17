"""Send a message: route 27 (FR-ING-01 to 06, design C.5.5).

One transaction claims the idempotency key, stores the message and creates one pending job
per enabled endpoint whose filters match, so the 202 means all of it is committed. The body
bytes are built once here and never rebuilt (DB-07).

A registered schema (FR-APP-03) is checked against `data` before anything is written. A tenant
with payload encryption on (FR-SEC-05) has the body sealed before the transaction opens, so
no transaction waits on the key provider.
"""

from datetime import UTC

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    BadRequestError,
    FieldError,
    IdempotencyConflictError,
    NotFoundError,
    PayloadTooLargeError,
    PlanLimitError,
    UnknownEventTypeError,
)
from webhooks.core.ids import new_id
from webhooks.domain.fingerprint import fingerprint
from webhooks.domain.messages import IDEMPOTENCY_TTL, MAX_BODY_BYTES, Accepted
from webhooks.domain.payload_envelope import build_envelope
from webhooks.domain.ports import SecretCipher, UnitOfWork
from webhooks.domain.secrets import body_context
from webhooks.domain.subscriptions import matches
from webhooks.domain.usage import utc_month_bounds
from webhooks.services.json_schema import schema_errors


class IngestionService:
    def __init__(self, uow: UnitOfWork, clock: Clock, cipher: SecretCipher) -> None:
        self._uow = uow
        self._clock = clock
        self._cipher = cipher

    async def send(
        self,
        tenant_id: str,
        app_ref: str,
        event_type: str,
        data: dict[str, object],
        idempotency_key: str | None,
        ordering_key: str | None = None,
    ) -> tuple[Accepted, bool]:
        """The 202 answer, and whether it is a replay of an earlier request with the key."""
        now = self._clock.now()
        try:
            body = build_envelope(event_type, now, data)
        except UnicodeEncodeError:
            raise BadRequestError("Strings must be valid Unicode: no lone surrogates.") from None
        if len(body) > MAX_BODY_BYTES:
            raise PayloadTooLargeError(f"The envelope is above {MAX_BODY_BYTES} bytes.")
        message_id, sealed = new_id("msg"), None
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            tenant = await repos.tenants.get(tenant_id)
        if tenant is not None and tenant.encrypt_payloads:
            # shortcut: one data key per message (one provider wrap each); share a cached
            # data key per tenant if the wrap shows up in the ingestion latency
            sealed = await self._cipher.seal(body, body_context(tenant_id, message_id))
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            if app is None:
                raise NotFoundError("Application not found.")
            registered = await repos.event_types.get_active(event_type)
            if registered is None:
                raise UnknownEventTypeError(f"{event_type} is not a registered event type.")
            if registered.schema is not None:
                problems = schema_errors(registered.schema, data)
                if problems:
                    raise FieldError("The data does not match the event type's schema.", problems)
            # read before the claim: the stored answer includes the match count
            endpoints = await repos.endpoints.list_enabled(app.id)
            matched = [e.id for e in endpoints if any(matches(f, event_type) for f in e.filters)]
            accepted = Accepted(message_id, event_type, now, len(matched))
            if idempotency_key is not None:
                digest = bytes.fromhex(fingerprint(app.id, event_type, data, ordering_key))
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
            if tenant is not None and tenant.monthly_message_limit is not None:
                locked = await repos.tenants.lock_for_limit(tenant_id)
                limit = locked.monthly_message_limit if locked else tenant.monthly_message_limit
                if limit is not None:
                    start, end = utc_month_bounds(now.astimezone(UTC))
                    if await repos.usage.month_messages(start, end) >= limit:
                        raise PlanLimitError(
                            f"Monthly message limit of {limit} reached for this plan."
                        )
            await repos.ingestion.add_message(app.id, accepted, body, sealed, ordering_key)
            await repos.ingestion.add_jobs(accepted.id, matched, now, ordering_key)
            await repos.usage.record_message(now.astimezone(UTC).date())
        return accepted, False
