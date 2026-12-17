"""Send a message: route 27 (FR-ING-01 to 06, design C.5.5).

One transaction claims the idempotency key, stores the message and creates one pending job
per enabled endpoint whose filters match, so the 202 means all of it is committed. The body
bytes are built once here and never rebuilt (DB-07).

A registered schema (FR-APP-03) is checked against `data` before anything is written. A tenant
with payload encryption on (FR-SEC-05) has the body sealed before the transaction opens, so
no transaction waits on the key provider.
"""

from contextlib import nullcontext
from datetime import UTC, datetime

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    BadRequestError,
    ConflictError,
    FieldError,
    IdempotencyConflictError,
    NotFoundError,
    PayloadTooLargeError,
    PlanLimitError,
    UnknownEventTypeError,
)
from webhooks.core.ids import new_id
from webhooks.domain.accounts import Tenant
from webhooks.domain.endpoints import Endpoint
from webhooks.domain.fingerprint import fingerprint
from webhooks.domain.messages import IDEMPOTENCY_TTL, MAX_BODY_BYTES, Accepted, JobSpec
from webhooks.domain.payload_envelope import build_envelope
from webhooks.domain.ports import Repositories, SecretCipher, Tracer, UnitOfWork
from webhooks.domain.secrets import SealedSecret, body_context
from webhooks.domain.subscriptions import matches
from webhooks.domain.transform import TransformError, build_transformed_envelope
from webhooks.domain.usage import utc_month_bounds
from webhooks.services.json_schema import schema_errors


def _build_job_specs(
    endpoints: list[Endpoint],
    event_type: str,
    now: object,
    data: dict[str, object],
    existing_ids: dict[str, str] | None = None,
) -> list[JobSpec]:
    assert isinstance(now, datetime)
    specs: list[JobSpec] = []
    for ep in endpoints:
        job_id = existing_ids[ep.id] if existing_ids and ep.id in existing_ids else new_id("job")
        if ep.transform is None:
            specs.append(JobSpec(job_id, ep.id))
            continue
        try:
            job_body = build_transformed_envelope(event_type, now, ep.transform, data)
        except TransformError:
            specs.append(JobSpec(job_id, ep.id, failed_error_class="transform_error"))
        else:
            specs.append(JobSpec(job_id, ep.id, body=job_body, body_size=len(job_body)))
    return specs


class IngestionService:
    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        cipher: SecretCipher,
        tracer: Tracer | None = None,
        *,
        write_outbox: bool = False,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._cipher = cipher
        self._tracer = tracer
        self._write_outbox = write_outbox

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
        message_id = new_id("msg")
        pre_endpoints: list[Endpoint] = []
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            tenant = await repos.tenants.get(tenant_id)
            if tenant is None or not tenant.encrypt_payloads:
                # nothing to seal before writing, so one transaction per message (NFR-PERF-07)
                return await self._store(
                    repos=repos,
                    tenant_id=tenant_id,
                    tenant=tenant,
                    app_ref=app_ref,
                    event_type=event_type,
                    data=data,
                    idempotency_key=idempotency_key,
                    ordering_key=ordering_key,
                    now=now,
                    message_id=message_id,
                    body=body,
                    sealed=None,
                    pre_endpoints=[],
                    pre_specs={},
                )
            pre_app = await repos.applications.get(app_ref)
            if pre_app is not None:
                pre_endpoints = [
                    e
                    for e in await repos.endpoints.list_enabled(pre_app.id)
                    if any(matches(f, event_type) for f in e.filters)
                ]
        # sealing may call the key provider, so it runs between the two transactions
        sealed = await self._cipher.seal(body, body_context(tenant_id, message_id))
        pre_specs: dict[str, JobSpec] = {}
        for spec in _build_job_specs(pre_endpoints, event_type, now, data):
            if spec.body is not None:
                sealed_job = await self._cipher.seal(spec.body, body_context(tenant_id, spec.id))
                spec = JobSpec(
                    spec.id,
                    spec.endpoint_id,
                    body=spec.body,
                    body_size=spec.body_size,
                    sealed=sealed_job,
                )
            pre_specs[spec.endpoint_id] = spec
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await self._store(
                repos=repos,
                tenant_id=tenant_id,
                tenant=tenant,
                app_ref=app_ref,
                event_type=event_type,
                data=data,
                idempotency_key=idempotency_key,
                ordering_key=ordering_key,
                now=now,
                message_id=message_id,
                body=body,
                sealed=sealed,
                pre_endpoints=pre_endpoints,
                pre_specs=pre_specs,
            )

    async def _store(
        self,
        repos: Repositories,
        tenant_id: str,
        tenant: Tenant | None,
        app_ref: str,
        event_type: str,
        data: dict[str, object],
        idempotency_key: str | None,
        ordering_key: str | None,
        now: datetime,
        message_id: str,
        body: bytes,
        sealed: SealedSecret | None,
        pre_endpoints: list[Endpoint],
        pre_specs: dict[str, JobSpec],
    ) -> tuple[Accepted, bool]:
        """Validate and write the message, its jobs and its usage in the caller's transaction.
        `sealed` is set only when the tenant encrypts payloads; `pre_endpoints` and `pre_specs`
        then hold the endpoints read and the jobs sealed before the transaction."""
        encrypt = sealed is not None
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
        endpoints = [
            e
            for e in await repos.endpoints.list_enabled(app.id)
            if any(matches(f, event_type) for f in e.filters)
        ]
        if encrypt:
            presealed = {e.id: e.transform for e in pre_endpoints}
            if any(
                e.transform is not None
                and (e.id not in presealed or presealed[e.id] != e.transform)
                for e in endpoints
            ):
                # its transformed body was not sealed before this transaction (FR-SEC-05)
                raise ConflictError("Endpoints changed during the request; retry it.")
        matched = [e.id for e in endpoints]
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
                    raise PlanLimitError(f"Monthly message limit of {limit} reached for this plan.")
        specs = [
            pre_specs[e.id]
            if e.id in pre_specs
            else _build_job_specs([e], event_type, now, data)[0]
            for e in endpoints
        ]
        traceparent = self._tracer.current_traceparent() if self._tracer is not None else None
        cm = (
            self._tracer.span(
                "ingestion.store",
                {
                    "tenant_id": tenant_id,
                    "app_id": app.id,
                    "message_id": accepted.id,
                },
            )
            if self._tracer is not None
            else nullcontext()
        )
        with cm:
            await repos.ingestion.add_message(app.id, accepted, body, sealed, ordering_key)
            await repos.ingestion.add_jobs(
                accepted.id,
                matched,
                now,
                ordering_key,
                specs,
                traceparent=traceparent,
                write_outbox=self._write_outbox,
            )
            await repos.usage.record_message(now.astimezone(UTC).date())
        return accepted, False
