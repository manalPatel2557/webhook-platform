"""DR-09 and design C.6.4: only the transitions of C.6.1 are allowed."""

import itertools

import pytest

from webhooks.domain.delivery_state import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    InvalidTransitionError,
    JobStatus,
    ensure_transition,
)

S = JobStatus


@pytest.mark.parametrize(
    ("current", "new", "ids"),
    [
        (None, S.PENDING, ("T1",)),
        (S.PENDING, S.IN_FLIGHT, ("T2",)),
        (S.RETRYING, S.IN_FLIGHT, ("T2",)),
        (S.IN_FLIGHT, S.IN_FLIGHT, ("T3",)),
        (S.IN_FLIGHT, S.PENDING, ("T4",)),
        (S.IN_FLIGHT, S.RETRYING, ("T4", "T6")),
        (S.IN_FLIGHT, S.SUCCEEDED, ("T5",)),
        (S.IN_FLIGHT, S.DEAD, ("T7",)),
        (S.IN_FLIGHT, S.CANCELLED, ("T8",)),
        (S.PENDING, S.CANCELLED, ("T9",)),
        (S.RETRYING, S.CANCELLED, ("T9",)),
    ],
)
def test_allowed_transitions(
    current: JobStatus | None, new: JobStatus, ids: tuple[str, ...]
) -> None:
    assert ensure_transition(current, new) == ids


def test_every_other_pair_is_rejected() -> None:
    sources: list[JobStatus | None] = [None, *JobStatus]
    for current, new in itertools.product(sources, JobStatus):
        if (current, new) in ALLOWED_TRANSITIONS:
            continue
        with pytest.raises(InvalidTransitionError):
            ensure_transition(current, new)


@pytest.mark.parametrize("terminal", sorted(TERMINAL_STATUSES))
def test_terminal_states_have_no_way_out(terminal: JobStatus) -> None:
    """T10: a replay creates a new job instead of reviving a finished one."""
    for new in JobStatus:
        with pytest.raises(InvalidTransitionError):
            ensure_transition(terminal, new)


def test_a_job_is_only_created_as_pending() -> None:
    for new in set(JobStatus) - {S.PENDING}:
        with pytest.raises(InvalidTransitionError):
            ensure_transition(None, new)
