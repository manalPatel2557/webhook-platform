"""Messages and their ingestion (FR-ING-01 to 06, DR-04, DR-06)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from webhooks.domain.secrets import SealedSecret

MAX_BODY_BYTES = 262_144  # DR-04: the stored envelope, 256 KB
MAX_REQUEST_BYTES = 270_336  # the proxy's limit: the envelope plus room for the request wrapper
IDEMPOTENCY_TTL = timedelta(hours=24)  # DR-06


@dataclass(frozen=True)
class JobSpec:
    """One delivery job created at ingestion or replay, optionally carrying transformed bytes."""

    id: str
    endpoint_id: str
    body: bytes | None = None
    body_size: int | None = None
    sealed: SealedSecret | None = None
    failed_error_class: str | None = None  # e.g. 'transform_error' -> dead immediately (FR-TRN-02)


@dataclass(frozen=True)
class Accepted:
    """The 202 answer, stored with the idempotency key so a retry gets it back unchanged."""

    id: str
    event_type: str
    created_at: datetime
    endpoints_matched: int


@dataclass(frozen=True)
class IdempotencyRecord:
    fingerprint: bytes
    response: Accepted


@dataclass(frozen=True)
class OutboxEntry:
    """NFR-SCAL-02: pointer published to Kafka by the outbox relay."""

    seq: int
    tenant_id: str
    job_id: str
    endpoint_id: str
    ordering_key: str | None = None


def kafka_partition_key(tenant_id: str, endpoint_id: str, ordering_key: str | None) -> str:
    """Preserve per-(endpoint, ordering_key) FIFO ordering in Kafka partitions (FR-DEL-15)."""
    return f"{tenant_id}:{endpoint_id}:{ordering_key or ''}"
