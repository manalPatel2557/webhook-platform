"""The worker's four short transactions around one delivery (design C.5.6, section 6).

CLAIM, ATTEMPT START, RENEW and RECORD each run in their own transaction, and none is open
while the HTTP request runs (FR-DEL-14). Every write after the claim is fenced by the lease's
token, so a worker that lost its lease changes nothing: those calls return False or None.
"""

import json
import logging
import random
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC
from typing import Any

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    HttpsRequiredError,
    KeyProviderUnavailableError,
    SecretCorruptError,
    SecretUnsealError,
    TransientDatabaseError,
    UrlNotAllowedError,
)
from webhooks.core.ids import id_time
from webhooks.domain.audit import AuditEvent
from webhooks.domain.delivery import (
    BREAKER_COOLDOWN,
    BREAKER_THRESHOLD,
    DEFER_DELAY,
    ENDPOINT_DISABLED,
    AttemptMissingError,
    DeliveryInput,
    Lease,
    Outcome,
    Started,
    counts_for_breaker,
    decide,
    redact_url,
)
from webhooks.domain.delivery_state import JobStatus
from webhooks.domain.endpoints import KIND_KAFKA, KIND_S3, s3_object_key
from webhooks.domain.ports import (
    DeliveryMetrics,
    KafkaDestinationClient,
    ObjectStorage,
    SecretCipher,
    Signer,
    Tracer,
    Transport,
    UnitOfWork,
    UrlGuard,
)
from webhooks.domain.retry_classes import ErrorClass, RetryClassTable
from webhooks.domain.secrets import (
    SecretVersion,
    body_context,
    context,
    destination_context,
    headers_context,
)

log = logging.getLogger(__name__)

RECORD_TRIES = 4  # the first try and up to 3 retries (C.5.6)
GONE = "gone"  # disabled_reason after a 410 (FR-DEL-11)
USER_AGENT = "WebhookPlatform/1.0"


class DeliveryService:
    def __init__(
        self,
        uow: UnitOfWork,
        worker_id: str,
        table: RetryClassTable,
        *,
        cipher: SecretCipher,
        guard: UrlGuard,
        transport: Transport,
        sign: Signer,
        clock: Clock,
        jitter: Callable[[], float] = random.random,
        metrics: DeliveryMetrics | None = None,
        tracer: Tracer | None = None,
        s3: ObjectStorage | None = None,
        kafka: KafkaDestinationClient | None = None,
    ) -> None:
        self._uow = uow
        self._worker = worker_id
        self._table = table
        self._cipher = cipher
        self._guard = guard
        self._transport = transport
        self._sign = sign
        self._clock = clock
        self._jitter = jitter
        self._metrics = metrics
        self._tracer = tracer
        self._s3 = s3
        self._kafka = kafka

    async def deliver(self, lease: Lease) -> bool:
        """One attempt for a claimed job (C.7.8): True if its result was recorded.

        The caller renews the lease while this runs; no transaction is open during the POST.
        """
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            target = await repos.jobs.delivery_input(lease)
            versions = await repos.secrets.active_versions(lease.endpoint_id, self._clock.now())
        if target is None:
            return False  # the lease was lost before we began
        span_ctx = (
            self._tracer.span(
                "worker.deliver",
                {
                    "tenant_id": lease.tenant_id,
                    "endpoint_id": lease.endpoint_id,
                    "job_id": lease.job_id,
                    "message_id": lease.message_id,
                },
                parent_traceparent=target.traceparent,
            )
            if self._tracer is not None
            else nullcontext()
        )
        with span_ctx:
            return await self._deliver_in_span(lease, target, versions)

    async def _deliver_in_span(
        self, lease: Lease, target: DeliveryInput, versions: list[SecretVersion]
    ) -> bool:
        url, body, capture = target.url, target.body, target.response_capture
        custom: dict[str, str] = {}
        dest_cfg: dict[str, Any] = {}
        try:
            if target.sealed_body is not None:  # FR-SEC-05
                ctx_id = target.body_context_id or lease.message_id
                body = await self._cipher.open(
                    target.sealed_body, body_context(lease.tenant_id, ctx_id)
                )
            if target.sealed_headers is not None:  # FR-END-08
                custom = json.loads(
                    await self._cipher.open(
                        target.sealed_headers, headers_context(lease.tenant_id, lease.endpoint_id)
                    )
                )
            if target.sealed_destination is not None:  # FR-DST-02 / FR-DST-01
                dest_cfg = json.loads(
                    await self._cipher.open(
                        target.sealed_destination,
                        destination_context(lease.tenant_id, lease.endpoint_id),
                    )
                )
            opened = [
                (
                    v.scheme,
                    await self._cipher.open(
                        v.sealed, context(lease.tenant_id, lease.endpoint_id, v.version)
                    ),
                )
                for v in versions
            ]
        except KeyProviderUnavailableError:
            log.warning("Key provider unavailable; deferring", extra={"job_id": lease.job_id})
            await self.defer(lease)
            return False
        except (SecretUnsealError, SecretCorruptError, ValueError) as exc:
            # Opening failed before any send: record an attempt so the retry table decides
            # (key_unavailable retries; a damaged value or bad JSON dead-letters, P1-02).
            # ValueError covers json.loads (JSONDecodeError, UnicodeDecodeError).
            error = (
                ErrorClass.KEY_UNAVAILABLE
                if isinstance(exc, SecretUnsealError)
                else ErrorClass.UNSEALABLE
            )
            log.warning(
                "Sealed value cannot be opened; recording failure",
                # the type only, never str(exc): no sealed or decrypted bytes in logs
                extra={
                    "job_id": lease.job_id,
                    "error_class": error.value,
                    "cause": type(exc).__name__,
                },
            )
            started = await self.start(lease)
            if started is None:
                return False
            if self._metrics is not None:
                self._metrics.attempt(
                    error.value,
                    None,
                    started.started_at.timestamp() - id_time(lease.message_id),
                )
            return await self.record(lease, started, Outcome(None, error))
        started = await self.start(lease)
        if started is None:
            return False
        try:
            if target.kind == KIND_KAFKA:
                brokers = [str(b) for b in dest_cfg.get("brokers", [])]
                addresses = []
                for broker in brokers:
                    host = broker.rsplit(":", 1)[0]
                    addrs = await self._guard.check(f"https://{host}")
                    addresses.append(addrs[0])
            else:
                addresses = await self._guard.check(url)  # again at every attempt (FR-END-02)
        except (UrlNotAllowedError, HttpsRequiredError) as refused:
            unresolvable = any(d["code"] == "unresolvable" for d in refused.details or [])
            outcome = Outcome(None, ErrorClass.DNS if unresolvable else ErrorClass.SSRF_BLOCKED)
        else:
            timestamp = int(self._clock.now().timestamp())  # refreshed on every retry
            v1_keys = [k for scheme, k in opened if scheme == "v1"]
            v2a_keys = [k for scheme, k in opened if scheme == "v2a"]
            mldsa_keys = [k for scheme, k in opened if scheme == "mldsa65"]
            sig = (
                self._sign(
                    lease.message_id,
                    timestamp,
                    body,
                    v1_keys,
                    ed25519_seeds=v2a_keys,
                    mldsa65_seeds=mldsa_keys,
                    endpoint_id=lease.endpoint_id,
                )
                if mldsa_keys
                else self._sign(
                    lease.message_id,
                    timestamp,
                    body,
                    v1_keys,
                    ed25519_seeds=v2a_keys,
                    endpoint_id=lease.endpoint_id,
                )
            )
            headers = {
                **custom,  # first, so the platform's own headers always win (FR-END-08)
                "content-type": "application/json",
                "user-agent": USER_AGENT,
                "webhook-id": lease.message_id,
                "webhook-timestamp": str(timestamp),
                "webhook-signature": sig,
            }
            if self._tracer is not None and (tp := self._tracer.current_traceparent()) is not None:
                headers["traceparent"] = tp
            http_ctx = (
                self._tracer.span(
                    "worker.http_post",
                    {
                        "tenant_id": lease.tenant_id,
                        "endpoint_id": lease.endpoint_id,
                        "job_id": lease.job_id,
                        "attempt_number": started.attempt_number,
                        "destination.kind": target.kind,
                        "url.target": redact_url(url),
                    },
                )
                if self._tracer is not None
                else nullcontext()
            )
            with http_ctx as sp:
                if target.kind == KIND_S3:
                    if self._s3 is None:
                        outcome = Outcome(None, ErrorClass.CONNECT)
                    else:
                        obj_key = s3_object_key(
                            dest_cfg.get("prefix", ""),
                            target.message_created_at or self._clock.now(),
                            lease.message_id,
                        )
                        outcome = await self._s3.put_object(
                            url,
                            addresses[0],
                            bucket=dest_cfg["bucket"],
                            region=dest_cfg.get("region", "us-east-1"),
                            access_key=dest_cfg["access_key_id"],
                            secret_key=dest_cfg["secret_access_key"],
                            key=obj_key,
                            body=body,
                            metadata={
                                "webhook-id": lease.message_id,
                                "webhook-timestamp": str(timestamp),
                                "webhook-signature": sig,
                            },
                        )
                elif target.kind == KIND_KAFKA:
                    if self._kafka is None:
                        outcome = Outcome(None, ErrorClass.CONNECT)
                    else:
                        rec_headers = {
                            "webhook-id": lease.message_id,
                            "webhook-timestamp": str(timestamp),
                            "webhook-signature": sig,
                        }
                        if "traceparent" in headers:
                            rec_headers["traceparent"] = headers["traceparent"]
                        outcome = await self._kafka.send(
                            [str(b) for b in dest_cfg.get("brokers", [])],
                            topic=str(dest_cfg["topic"]),
                            key=(target.ordering_key or lease.message_id).encode(),
                            value=body,
                            headers=rec_headers,
                            sasl_username=dest_cfg.get("sasl_username"),
                            sasl_password=dest_cfg.get("sasl_password"),
                            use_tls=bool(dest_cfg.get("tls", False)),
                        )
                else:
                    outcome = await self._transport.post(
                        url, addresses[0], headers, body, capture=capture
                    )
                if sp is not None:
                    if outcome.status_code is not None:
                        sp.set_attribute("http.status_code", outcome.status_code)
                    if outcome.error is not None:
                        sp.set_attribute("error_class", outcome.error.value)
        if self._metrics is not None:
            self._metrics.attempt(
                outcome.error.value if outcome.error else None,
                outcome.latency_ms / 1000 if outcome.latency_ms is not None else None,
                started.started_at.timestamp() - id_time(lease.message_id),
            )
        return await self.record(lease, started, outcome)

    async def report_queue(self) -> None:
        """Queue depth and breaker states for the metrics (NFR-OBS-01)."""
        if self._metrics is None:
            return
        async with self._uow.begin() as repos:  # a lookup function: no tenant context
            depth, breakers = await repos.jobs.queue_stats()
        self._metrics.queue(depth, breakers)

    async def due_tenants(self, limit: int) -> list[str]:
        async with self._uow.begin() as repos:  # a lookup function: no tenant context needed
            return await repos.jobs.due_tenants(limit)

    async def claim(
        self, tenant_id: str, max_endpoints: int = 10, per_endpoint_cap: int = 10
    ) -> list[Lease]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.jobs.claim(tenant_id, self._worker, max_endpoints, per_endpoint_cap)

    async def claim_job(self, tenant_id: str, job_id: str) -> Lease | None:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.jobs.claim_job(tenant_id, job_id, self._worker)

    async def start(self, lease: Lease) -> Started | None:
        """None: the lease was lost or its attempts are used up; send nothing."""
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.start_attempt(lease, self._worker)

    async def renew(self, lease: Lease) -> bool:
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.renew(lease)

    async def defer(self, lease: Lease) -> bool:
        """The key provider is down before the attempt (T4): the attempt is not used up."""
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            return await repos.jobs.defer(lease, DEFER_DELAY)

    async def record(self, lease: Lease, started: Started, outcome: Outcome) -> bool:
        """True if this result is the job's; False if a newer claim owns it, or RECORD broke
        an invariant and the job waits for takeover."""
        for attempt in range(RECORD_TRIES):
            try:
                return await self._record(lease, started, outcome, retried=attempt > 0)
            except TransientDatabaseError:
                if attempt == RECORD_TRIES - 1:
                    raise
                log.info("RECORD rolled back; retrying", extra={"job_id": lease.job_id})
            except AttemptMissingError:
                log.error("RECORD found no open attempt", extra={"job_id": lease.job_id})
                return False
        raise AssertionError("unreachable")  # pragma: no cover

    async def _record(
        self, lease: Lease, started: Started, outcome: Outcome, *, retried: bool
    ) -> bool:
        async with self._uow.begin(tenant_id=lease.tenant_id) as repos:
            enabled, now = await repos.endpoints.lock_for_record(lease.endpoint_id)
            decision = decide(
                outcome,
                attempt_count=started.attempt_number,
                short_failures=lease.short_failures,
                endpoint_enabled=enabled,
                table=self._table,
                now=now,
                jitter=self._jitter,
            )
            error_class = outcome.error.value if outcome.error else None
            if not await repos.jobs.finish_job(lease, decision, error_class):
                # an earlier try may have committed: then our attempt row is already closed
                return retried and await repos.jobs.attempt_finished(lease, started)
            if await repos.jobs.finish_attempt(lease, started, outcome) != 1:
                raise AttemptMissingError("No open attempt for this lease.")  # rolls back
            await repos.usage.record_attempt(
                now.astimezone(UTC).date(), lease.size if outcome.error is None else 0
            )
            if decision.status is JobStatus.DEAD:
                await repos.notices.fold(lease.endpoint_id, dead=1)  # FR-END-06
            if counts_for_breaker(outcome):
                await repos.endpoints.count_failure(
                    lease.endpoint_id, BREAKER_THRESHOLD, BREAKER_COOLDOWN
                )
            if outcome.error is None:
                await repos.endpoints.record_success(lease.endpoint_id, started.started_at)
            elif decision.gate_pause is not None:
                await repos.endpoints.close_gate(lease.endpoint_id, decision.gate_pause)
            elif decision.gone:
                await repos.endpoints.disable(lease.endpoint_id, GONE)
                await repos.jobs.cancel_waiting([lease.endpoint_id], ENDPOINT_DISABLED)
                await repos.notices.fold(lease.endpoint_id, disabled=True)  # FR-END-06
                await repos.audit.append(
                    AuditEvent(
                        lease.tenant_id,
                        "system",
                        None,
                        "endpoint.disabled_by_410",
                        "endpoint",
                        lease.endpoint_id,
                    )
                )
        return True
