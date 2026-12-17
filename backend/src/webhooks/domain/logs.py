"""What the delivery log shows: messages, their deliveries and attempts (FR-LOG-01, 02, 06).

A message's status is derived from its jobs, never stored, because messages are immutable
(DR-07; C.8.6): `pending` if any job is pending, retrying or in flight; otherwise `failed` if
any is dead or cancelled; otherwise `succeeded`; `no_endpoints` if it matched none.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from webhooks.domain.secrets import SealedSecret

MessageStatus = Literal["pending", "failed", "succeeded", "no_endpoints"]
AttemptStatus = Literal["succeeded", "failed"]  # an attempt still running matches neither


@dataclass(frozen=True)
class MessageFilter:
    event_type: str | None = None
    status: MessageStatus | None = None
    since: datetime | None = None  # inclusive
    until: datetime | None = None  # exclusive


@dataclass(frozen=True)
class MessageSummary:
    """A message in a list: its size, never its body (FR-LOG-06)."""

    id: str
    event_type: str
    created_at: datetime
    body_size: int
    status: MessageStatus


@dataclass(frozen=True)
class Delivery:
    """One job of a message: its route to one endpoint (route 29)."""

    endpoint_id: str
    job_id: str
    status: str
    attempt_count: int
    next_attempt_at: datetime | None  # None once the job is finished
    last_error_class: str | None


@dataclass(frozen=True)
class MessageDetail:
    summary: MessageSummary
    body: bytes  # the stored bytes, shown as they were delivered (DB-07)
    deliveries: list[Delivery]
    sealed: SealedSecret | None = None  # FR-SEC-05: `body` is the ciphertext until opened


@dataclass(frozen=True)
class Attempt:
    id: str
    job_id: str
    endpoint_id: str
    message_id: str
    attempt_number: int
    started_at: datetime
    finished_at: datetime | None
    status_code: int | None
    latency_ms: int | None
    error_class: str | None
    response_excerpt: str | None
    response_headers_safe: dict[str, str] | None = None


REPLAY_STATUSES = ("dead", "cancelled")  # what a bulk replay may resend (FR-LOG-04)
REPLAY_PAGE = 500  # jobs per page of a bulk replay


@dataclass(frozen=True)
class ReplayTask:
    id: str
    endpoint_id: str
    since: datetime
    statuses: list[str]
    status: str  # pending, running, done or failed
    replayed: int
    created_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True)
class ReplayPageItem:
    original_job_id: str
    message_id: str
    event_type: str
    message_created_at: datetime
    body: bytes
    sealed: SealedSecret | None = None


@dataclass(frozen=True)
class ReplayPage:
    task_id: str
    endpoint_id: str
    cursor_at: datetime | None
    cursor_id: str | None
    transform: dict[str, object] | None
    encrypt_payloads: bool
    items: list[ReplayPageItem]
