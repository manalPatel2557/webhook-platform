"""Endpoints (FR-END-01 to 03, 09, 10): where an application's messages are delivered."""

from dataclasses import dataclass
from datetime import datetime

from webhooks.domain.secrets import SigningVersion

MAX_URL_LENGTH = 2048
ENDPOINT_QUOTA = 50  # per application, non-deleted endpoints; also bounds fan-out (FR-ING-04)

# Why an endpoint is disabled. The worker adds `gone` (410, FR-DEL-11) and `failing` (FR-END-05).
MANUAL = "manual"
DELETED = "deleted"
APPLICATION_ARCHIVED = "application_archived"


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
