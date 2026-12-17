"""Endpoints (FR-END-01 to 03, 09, 10): where an application's messages are delivered."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from webhooks.domain.secrets import SigningVersion

MAX_URL_LENGTH = 2048
MAX_IN_FLIGHT = 10  # default concurrent requests per endpoint (FR-DEL-08, DB-13)
KIND_HTTP = "http"
KIND_S3 = "s3"
KIND_KAFKA = "kafka"
ENDPOINT_KINDS = (KIND_HTTP, KIND_S3, KIND_KAFKA)

# Why an endpoint is disabled. The worker adds `gone` (410, FR-DEL-11) and `failing` (FR-END-05).
MANUAL = "manual"
DELETED = "deleted"
APPLICATION_ARCHIVED = "application_archived"
FAILING = "failing"  # no success for 5 days, a failure in the last day (FR-END-05)


@dataclass(frozen=True)
class Endpoint:
    id: str
    application_id: str
    url: str
    description: str | None
    filters: list[str]
    enabled: bool
    disabled_reason: str | None
    disabled_at: datetime | None
    last_success_at: datetime | None
    throttled_until: datetime | None  # the 429 gate (gate_not_before)
    created_at: datetime
    updated_at: datetime
    signing: list[SigningVersion]  # secret versions, never the secrets (C.8.7)
    max_in_flight: int = MAX_IN_FLIGHT  # FR-DEL-08
    rate_limit: int | None = None  # deliveries per second, None for no limit (FR-END-04)
    header_names: list[str] = field(default_factory=list)  # FR-END-08; values stay sealed
    ordered: bool = False  # FR-DEL-15: serialise deliveries per ordering key
    transform: dict[str, Any] | None = None  # FR-TRN-01: declarative JSON template
    kind: str = KIND_HTTP  # http, s3 (FR-DST-02), or kafka (FR-DST-01)


def s3_object_key(prefix: str, created_at: datetime, message_id: str) -> str:
    """FR-DST-02 object key `{prefix}/{yyyy}/{mm}/{dd}/{message_id}.json`."""
    date_part = created_at.strftime("%Y/%m/%d")
    clean = prefix.strip("/")
    return f"{clean}/{date_part}/{message_id}.json" if clean else f"{date_part}/{message_id}.json"


# Custom headers (FR-END-08): names are HTTP tokens, values one line; the platform's own
# headers cannot be replaced, so a custom header never breaks signing or framing.
MAX_HEADERS = 20
HEADER_NAME = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}")
HEADER_VALUE = re.compile(r"[^\r\n\x00]{0,1024}")
MASK = "********"
_RESERVED = {
    "content-type",
    "content-length",
    "host",
    "user-agent",
    "transfer-encoding",
    "connection",
    "te",
    "upgrade",
    "trailer",
    "keep-alive",
    "proxy-connection",
}


def is_reserved_header(name: str) -> bool:
    lowered = name.lower()
    return lowered in _RESERVED or lowered.startswith("webhook-")
