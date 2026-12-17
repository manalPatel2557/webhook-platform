"""Routes 27-31: send a message, and the delivery log (FR-ING-01, FR-LOG-01, 02, 06; C.8.7)."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.event_types import NAME


class MessageCreate(Request):
    event_type: str = Field(max_length=100, pattern=f"^{NAME.pattern}$")  # for example invoice.paid
    data: dict[str, Any]  # must be a JSON object; sent to receivers with the sender's exact digits
    ordering_key: str | None = Field(
        default=None, min_length=1, max_length=128, pattern=r"^[\x20-\x7e]{1,128}$"
    )  # FR-DEL-15: serialise delivery for ordered endpoints under this key


class MessageAccepted(BaseModel):
    id: str
    event_type: str
    created_at: Timestamp
    endpoints_matched: int


class MessageOut(BaseModel):
    """A message in a list: its size, never its body (FR-LOG-06)."""

    id: str
    event_type: str
    created_at: Timestamp
    body_size: int
    status: Literal["pending", "failed", "succeeded", "no_endpoints"]


class MessagePage(BaseModel):
    data: list[MessageOut]
    next_cursor: str | None


class DeliveryOut(BaseModel):
    endpoint_id: str
    job_id: str
    status: str
    attempt_count: int
    next_attempt_at: Timestamp | None
    last_error_class: str | None


class MessageHead(MessageOut):
    deliveries: list[DeliveryOut]


class MessageDetailOut(MessageHead):
    """Route 29. `body` is the envelope exactly as delivered, so numbers keep every digit."""

    body: dict[str, Any]


class ReplayRequest(Request):
    endpoint_id: str | None = None  # omitted: every original endpoint still enabled


class ReplayedJob(BaseModel):
    endpoint_id: str
    job_id: str


class ReplayAccepted(BaseModel):
    """Route 32: one new job per endpoint; each is sent with the message's own webhook-id."""

    data: list[ReplayedJob]


class AttemptOut(BaseModel):
    id: str
    job_id: str
    endpoint_id: str
    message_id: str
    attempt_number: int
    started_at: Timestamp
    finished_at: Timestamp | None
    status_code: int | None
    latency_ms: int | None
    error_class: str | None
    response_excerpt: str | None  # null unless the tenant turned capture on (FR-LOG-02)
    response_headers_safe: dict[str, str] | None = None  # allowlisted headers (FR-LOG-07)


class AttemptPage(BaseModel):
    data: list[AttemptOut]
    next_cursor: str | None
