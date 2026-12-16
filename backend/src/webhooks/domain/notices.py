"""Failure notices to owners and admins (FR-END-06).

Events of one endpoint fold into its one open notice (deduplicated and grouped); a notice is
sent at most once an hour per endpoint, retried with backoff, and dropped after the last try.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

NOTICE_INTERVAL = timedelta(hours=1)  # at most one email per endpoint per hour
NOTICE_LEASE = timedelta(minutes=10)  # a sender's claim; another may retry after it
NOTICE_TRIES = 5
NOTICE_BATCH = 20


def retry_delay(attempts: int) -> timedelta:
    """1, 2, 4, 8 minutes after failed tries 1 to 4."""
    return timedelta(minutes=2 ** (attempts - 1))


@dataclass(frozen=True)
class Notice:
    id: int
    tenant_id: str
    endpoint_id: str
    application_id: str
    url_host: str  # never the full URL: it may carry credentials (FR-OPS-07)
    disabled: bool
    dead_jobs: int
    first_at: datetime
    last_at: datetime
    attempts: int
    sent_at: datetime | None = None


def render(notice: Notice) -> tuple[str, str]:
    """Subject and plain-text body. IDs and host only: no payloads, URLs or secrets."""
    what = []
    if notice.disabled:
        what.append("was disabled after it answered 410 Gone")
    if notice.dead_jobs:
        what.append(f"has {notice.dead_jobs} message(s) that failed every retry")
    subject = f"Webhook endpoint {notice.endpoint_id} needs attention"
    body = (
        f"Endpoint {notice.endpoint_id} ({notice.url_host}) of application "
        f"{notice.application_id} {' and '.join(what)}.\n"
        f"Between {notice.first_at.isoformat()} and {notice.last_at.isoformat()}.\n"
        "Check its delivery log, fix the receiver, then enable or replay.\n"
    )
    return subject, body
