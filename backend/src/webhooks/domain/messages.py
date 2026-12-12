"""Messages and their ingestion (FR-ING-01 to 06, DR-04, DR-06)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

MAX_BODY_BYTES = 262_144  # DR-04: the stored envelope, 256 KB
MAX_REQUEST_BYTES = 270_336  # the proxy's limit: the envelope plus room for the request wrapper
IDEMPOTENCY_TTL = timedelta(hours=24)  # DR-06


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
