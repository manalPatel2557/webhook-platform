"""One delivery after its claim: the lease, the attempt's outcome, and what RECORD writes (C.5.6).

`decide` turns an outcome into the job's next state. It is pure: the database clock, the
endpoint's state and the jitter come in as arguments, so tests can pin every one of them.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from webhooks.core.errors import WebhookError
from webhooks.domain.delivery_state import JobStatus, ensure_transition
from webhooks.domain.retry_classes import ErrorClass, RetryClass, RetryClassTable
from webhooks.domain.retry_policy import decide_after_failure, gate_pause, parse_retry_after
from webhooks.domain.secrets import SealedSecret

LEASE = timedelta(seconds=60)  # renewed every 20 s while the request runs
DEFER_DELAY = timedelta(seconds=30)  # key provider down (T4)
ENDPOINT_DISABLED = "endpoint_disabled"  # T8 on a disabled endpoint, T9
ENDPOINT_GONE = "endpoint_gone"  # T8 on 410


class AttemptMissingError(WebhookError):
    """RECORD found no open attempt for its lease: an invariant broke (C.5.6 RECORD integrity)."""

    code = "attempt_missing"


@dataclass(frozen=True)
class Lease:
    """A job this worker owns until `lease_until`, proven by `token` on every write."""

    tenant_id: str
    job_id: str
    message_id: str
    endpoint_id: str
    token: int
    attempt_count: int  # authorized attempts before this one
    short_failures: int
    size: int = 0  # body bytes, for the worker's byte bound (FR-DEL-10)


@dataclass(frozen=True)
class DeliveryInput:
    """What one attempt sends. A sealed body or headers are opened by the worker outside any
    transaction (FR-SEC-05, FR-END-08)."""

    url: str
    body: bytes  # the stored bytes; the ciphertext when `sealed_body` is set
    response_capture: bool
    sealed_body: SealedSecret | None = None
    sealed_headers: SealedSecret | None = None
    body_context_id: str | None = None  # job_id when per-job body is sealed, else message_id
    traceparent: str | None = None  # W3C trace context propagated from ingestion (FR-OPS-08)
    kind: str = "http"  # http, s3 (FR-DST-02), or kafka (FR-DST-01)
    message_created_at: datetime | None = None
    sealed_destination: SealedSecret | None = None
    ordering_key: str | None = None


@dataclass(frozen=True)
class Started:
    attempt_number: int
    started_at: datetime  # database time; RECORD uses it for the gate rule


@dataclass(frozen=True)
class Outcome:
    """How the request went. `error` is None exactly for a 2xx within the timeout."""

    latency_ms: int | None
    error: ErrorClass | None = None
    status_code: int | None = None
    retry_after: tuple[str, ...] = ()  # every Retry-After header value, as received
    response_date: str | None = None  # the response's Date header
    excerpt: str | None = None  # only when the tenant turned capture on (FR-LOG-02)
    response_headers: str | None = None  # allowlisted headers, redacted JSON (FR-LOG-07)


@dataclass(frozen=True)
class Decision:
    status: JobStatus
    retry_class: RetryClass | None
    short_failures: int
    delay: timedelta | None  # retrying only: next attempt is this long after now
    cancel_reason: str | None = None
    gate_pause: timedelta | None = None  # a 429 closes the endpoint's gate this long
    gone: bool = False  # a 410 disables the endpoint (FR-DEL-11)


def decide(
    outcome: Outcome,
    *,
    attempt_count: int,
    short_failures: int,
    endpoint_enabled: bool,
    table: RetryClassTable,
    now: datetime,
    jitter: Callable[[], float],
) -> Decision:
    """`attempt_count` includes this attempt; `now` is the database clock (C.5.6)."""
    if outcome.error is None:
        decision = Decision(JobStatus.SUCCEEDED, None, 0, None)
    else:
        retry_class = table.classify(outcome.error, outcome.status_code)
        retry_after = (
            parse_retry_after(
                outcome.retry_after,
                status_code=outcome.status_code,
                response_date=outcome.response_date,
                now=now,
            )
            if outcome.status_code is not None
            else None
        )
        after = decide_after_failure(
            retry_class=retry_class,
            attempt_count=attempt_count,
            short_failures=short_failures,
            retry_after=retry_after,
            jitter=jitter,
        )
        pause = gate_pause(retry_after) if outcome.status_code == 429 else None
        if not endpoint_enabled:  # disabled meanwhile: any failure ends the job (T8)
            decision = Decision(
                JobStatus.CANCELLED, retry_class, after.short_failures, None, ENDPOINT_DISABLED
            )
        elif retry_class is RetryClass.DISABLE:
            decision = Decision(
                JobStatus.CANCELLED,
                retry_class,
                after.short_failures,
                None,
                ENDPOINT_GONE,
                gone=True,
            )
        else:
            decision = Decision(
                after.status, retry_class, after.short_failures, after.delay, None, pause
            )
    ensure_transition(JobStatus.IN_FLIGHT, decision.status)
    return decision


# FR-DEL-07: the circuit breaker on each endpoint
BREAKER_THRESHOLD = 10  # consecutive counting failures that open it
BREAKER_COOLDOWN = timedelta(seconds=60)  # open, then half-open with exactly one probe
_BREAKER_ERRORS = frozenset(
    {ErrorClass.DNS, ErrorClass.CONNECT, ErrorClass.TLS, ErrorClass.TIMEOUT}
)


def counts_for_breaker(outcome: Outcome) -> bool:
    """Network, DNS, TLS and timeout errors and 5xx count; 429, 3xx, other 4xx and SSRF refusals
    neither count nor reset the streak; a success resets it (handled by the caller)."""
    if outcome.error in _BREAKER_ERRORS:
        return True
    return outcome.error is ErrorClass.HTTP and (outcome.status_code or 0) >= 500


def redact_url(url: str) -> str:
    """Scheme, host (and optional port), and path only: strip userinfo, query, and fragment."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return f"{parts.scheme}://{host}{parts.path}"
