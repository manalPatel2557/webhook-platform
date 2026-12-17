"""Inbound webhook sources (FR-INB-01 to FR-INB-03)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

SCHEME_STANDARD_V1 = "standard_v1"
SCHEME_HMAC_SHA256 = "hmac_sha256"
INBOUND_SCHEMES = (SCHEME_STANDARD_V1, SCHEME_HMAC_SHA256)
ENCODINGS = ("hex", "base64")
MAX_TIMESTAMP_SKEW = timedelta(minutes=5)


@dataclass(frozen=True)
class InboundSource:
    id: str
    application_id: str
    name: str
    event_type: str
    scheme: str
    header_name: str | None
    encoding: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class StoredInboundSource:
    """What `lookup.lookup_inbound_source` returns before the tenant is known."""

    tenant_id: str
    id: str
    application_id: str
    event_type: str
    scheme: str
    header_name: str | None
    encoding: str | None
    enabled: bool


def inbound_idempotency_key(source_id: str, sender_message_id: str) -> str:
    """Scope sender deduplication IDs to their inbound source so sources never collide."""
    return f"inb:{source_id}:{sender_message_id}"
