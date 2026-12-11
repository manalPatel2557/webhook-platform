"""What happens after a failed attempt: next delay, dead-letter or cancel (design C.6.2).

Two counters decide. `attempt_count` counts every authorized attempt and indexes the long
schedule; `short_failures` counts consecutive short-class failures and indexes the short
schedule. A valid Retry-After on 429, 502, 503 or 504 replaces the delay (FR-DEL-12).
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

from webhooks.domain.delivery_state import JobStatus
from webhooks.domain.retry_classes import RetryClass

# Delay after failure number n is SCHEDULE[n - 1] (one-based, design C.6.2).
LONG_SCHEDULE = tuple(
    timedelta(seconds=s)
    for s in (5, 5 * 60, 30 * 60, 2 * 3600, 5 * 3600, 10 * 3600, 14 * 3600, 20 * 3600, 24 * 3600)
)
SHORT_SCHEDULE = (timedelta(minutes=5), timedelta(minutes=55))
MAX_ATTEMPTS = len(LONG_SCHEDULE) + 1  # 10
MAX_SHORT_FAILURES = len(SHORT_SCHEDULE) + 1  # 3
MAX_JITTER = 0.2  # up to 20% added to every scheduled delay (FR-DEL-03)

RETRY_AFTER_STATUSES = frozenset({429, 502, 503, 504})
RETRY_AFTER_MIN = timedelta(seconds=1)
RETRY_AFTER_MAX = timedelta(hours=24)
DEFAULT_GATE_PAUSE = timedelta(seconds=5)  # 429 without a valid Retry-After (DB-05)

_SECONDS = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class FailureDecision:
    status: JobStatus  # retrying, dead or cancelled
    short_failures: int  # value to store on the job
    delay: timedelta | None  # None unless status is retrying


def decide_after_failure(
    *,
    retry_class: RetryClass,
    attempt_count: int,
    short_failures: int,
    retry_after: timedelta | None = None,
    jitter: Callable[[], float],
) -> FailureDecision:
    """Decide the job's next state after a failed attempt.

    attempt_count already includes the attempt that just failed. `jitter` returns a
    fraction in [0, 1) and is scaled to MAX_JITTER; tests pass a fixed value. A failure on
    an endpoint disabled meanwhile is cancelled by the caller (T8), not decided here.
    """
    if not 1 <= attempt_count <= MAX_ATTEMPTS:
        raise ValueError(f"attempt_count must be 1..{MAX_ATTEMPTS}, got {attempt_count}")
    streak = short_failures + 1 if retry_class is RetryClass.SHORT else 0

    if retry_class is RetryClass.DISABLE:
        return FailureDecision(JobStatus.CANCELLED, streak, None)
    if (
        retry_class is RetryClass.NO_RETRY
        or attempt_count >= MAX_ATTEMPTS
        or streak >= MAX_SHORT_FAILURES
    ):
        return FailureDecision(JobStatus.DEAD, streak, None)

    if retry_after is not None:
        delay = retry_after
    elif retry_class is RetryClass.SHORT:
        delay = SHORT_SCHEDULE[streak - 1] * (1 + MAX_JITTER * jitter())
    else:
        delay = LONG_SCHEDULE[attempt_count - 1] * (1 + MAX_JITTER * jitter())
    return FailureDecision(JobStatus.RETRYING, streak, delay)


def parse_retry_after(
    values: Sequence[str],
    *,
    status_code: int,
    response_date: str | None,
    now: datetime,
) -> timedelta | None:
    """Turn the response's Retry-After header(s) into a bounded delay, or None if unusable.

    Accepts one header that is either whole seconds or an HTTP date (RFC 9110). A date is
    measured against the response's own Date header when that parses, so a receiver with a
    wrong clock still gets the pause it meant; otherwise against `now` (the database clock).
    Anything else (missing, repeated, negative, fractional, unparseable) returns None.
    """
    if status_code not in RETRY_AFTER_STATUSES or len(values) != 1:
        return None
    value = values[0].strip()
    if _SECONDS.fullmatch(value):
        delay = timedelta(seconds=int(value))
    else:
        target = _parse_http_date(value)
        if target is None:
            return None
        delay = target - (_parse_http_date(response_date) or now)
    return min(max(delay, RETRY_AFTER_MIN), RETRY_AFTER_MAX)


def gate_pause(retry_after: timedelta | None) -> timedelta:
    """How long a 429 pauses the whole endpoint (DB-05, FR-DEL-12 as changed by CR-01)."""
    return retry_after if retry_after is not None else DEFAULT_GATE_PAUSE


def _parse_http_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
