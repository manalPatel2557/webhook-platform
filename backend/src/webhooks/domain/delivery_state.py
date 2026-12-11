"""Delivery job states and the transitions allowed between them (DR-09, design C.6.1).

This module is the single list of legal moves. Repositories call `ensure_transition`
before writing a new status, so a bug elsewhere cannot move a job along an edge the
state machine does not have.
"""

from enum import StrEnum

from webhooks.core.errors import WebhookError


class JobStatus(StrEnum):
    PENDING = "pending"
    IN_FLIGHT = "in_flight"
    RETRYING = "retrying"
    SUCCEEDED = "succeeded"
    DEAD = "dead"
    CANCELLED = "cancelled"


TERMINAL_STATUSES = frozenset({JobStatus.SUCCEEDED, JobStatus.DEAD, JobStatus.CANCELLED})

# (from, to) -> the transition IDs of design C.6.1 that use this edge.
# None as "from" means the job is being created.
ALLOWED_TRANSITIONS: dict[tuple[JobStatus | None, JobStatus], tuple[str, ...]] = {
    (None, JobStatus.PENDING): ("T1",),  # ingest or replay
    (JobStatus.PENDING, JobStatus.IN_FLIGHT): ("T2",),  # claim
    (JobStatus.RETRYING, JobStatus.IN_FLIGHT): ("T2",),
    (JobStatus.IN_FLIGHT, JobStatus.IN_FLIGHT): ("T3",),  # takeover of an expired lease
    (JobStatus.IN_FLIGHT, JobStatus.PENDING): ("T4",),  # key provider down, no attempt yet
    (JobStatus.IN_FLIGHT, JobStatus.RETRYING): (
        "T4",
        "T6",
    ),  # deferral, or failure with retries left
    (JobStatus.IN_FLIGHT, JobStatus.SUCCEEDED): ("T5",),
    (JobStatus.IN_FLIGHT, JobStatus.DEAD): ("T7",),
    (JobStatus.IN_FLIGHT, JobStatus.CANCELLED): ("T8",),
    (JobStatus.PENDING, JobStatus.CANCELLED): ("T9",),  # endpoint disabled
    (JobStatus.RETRYING, JobStatus.CANCELLED): ("T9",),
}


class InvalidTransitionError(WebhookError):
    code = "invalid_transition"


def ensure_transition(current: JobStatus | None, new: JobStatus) -> tuple[str, ...]:
    """Return the transition IDs for current -> new, or raise if the edge does not exist.

    Terminal states have no outgoing edges (T10): a replay creates a new job instead.
    """
    try:
        return ALLOWED_TRANSITIONS[(current, new)]
    except KeyError:
        raise InvalidTransitionError(f"{current} -> {new} is not allowed") from None
