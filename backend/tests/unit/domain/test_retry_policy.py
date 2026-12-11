"""Design C.6.2 and C.6.4: retry schedules, the two counters, jitter and Retry-After."""

from datetime import UTC, datetime, timedelta

import pytest

from webhooks.domain.delivery_state import JobStatus
from webhooks.domain.retry_classes import RetryClass
from webhooks.domain.retry_policy import (
    DEFAULT_GATE_PAUSE,
    LONG_SCHEDULE,
    MAX_ATTEMPTS,
    FailureDecision,
    decide_after_failure,
    gate_pause,
    parse_retry_after,
)

LONG, SHORT = RetryClass.LONG, RetryClass.SHORT


def no_jitter() -> float:
    return 0.0


def fail(
    retry_class: RetryClass, attempt: int, short: int, retry_after: timedelta | None = None
) -> FailureDecision:
    return decide_after_failure(
        retry_class=retry_class,
        attempt_count=attempt,
        short_failures=short,
        retry_after=retry_after,
        jitter=no_jitter,
    )


def run(classes: list[RetryClass]) -> list[FailureDecision]:
    """Feed a sequence of failures through the policy, carrying the counters like the job row."""
    short, out = 0, []
    for attempt, retry_class in enumerate(classes, start=1):
        decision = fail(retry_class, attempt, short)
        short = decision.short_failures
        out.append(decision)
    return out


def test_ten_long_failures_follow_the_schedule_then_die() -> None:
    decisions = run([LONG] * MAX_ATTEMPTS)
    assert [d.delay for d in decisions[:-1]] == list(LONG_SCHEDULE)
    assert all(d.status is JobStatus.RETRYING for d in decisions[:-1])
    assert decisions[-1] == FailureDecision(JobStatus.DEAD, 0, None)


def test_three_short_failures_die() -> None:
    decisions = run([SHORT] * 3)
    assert [d.delay for d in decisions[:2]] == [timedelta(minutes=5), timedelta(minutes=55)]
    assert decisions[2].status is JobStatus.DEAD


def test_500_then_three_404s_die_on_the_third_404() -> None:
    assert [d.status for d in run([LONG, SHORT, SHORT, SHORT])][-1] is JobStatus.DEAD


def test_a_500_resets_the_short_streak() -> None:
    assert run([SHORT, LONG, SHORT, SHORT])[-1].status is JobStatus.RETRYING


def test_mixed_classes_index_the_long_schedule_by_total_attempts() -> None:
    """404, 500, 500 waits 5 min, 5 min, 30 min (design C.6.2, "Mixed classes")."""
    delays = [d.delay for d in run([SHORT, LONG, LONG])]
    assert delays == [timedelta(minutes=5), timedelta(minutes=5), timedelta(minutes=30)]


def test_disable_cancels_and_no_retry_dies() -> None:
    assert fail(RetryClass.DISABLE, 1, 0).status is JobStatus.CANCELLED
    assert fail(RetryClass.NO_RETRY, 1, 0).status is JobStatus.DEAD


@pytest.mark.parametrize("draw", [0.0, 0.5, 0.999])
def test_jitter_adds_up_to_20_percent(draw: float) -> None:
    decision = decide_after_failure(
        retry_class=LONG, attempt_count=3, short_failures=0, jitter=lambda: draw
    )
    assert decision.delay == timedelta(minutes=30) * (1 + 0.2 * draw)


def test_retry_after_replaces_the_scheduled_delay() -> None:
    assert fail(LONG, 1, 0, retry_after=timedelta(seconds=120)).delay == timedelta(seconds=120)


def test_retry_after_does_not_save_a_job_with_no_attempts_left() -> None:
    assert fail(LONG, MAX_ATTEMPTS, 0, retry_after=timedelta(seconds=30)).status is JobStatus.DEAD


@pytest.mark.parametrize("attempt", [0, MAX_ATTEMPTS + 1])
def test_attempt_count_out_of_range(attempt: int) -> None:
    with pytest.raises(ValueError, match="attempt_count"):
        fail(LONG, attempt, 0)


NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def retry_after(values: list[str], status: int = 429, date: str | None = None) -> timedelta | None:
    return parse_retry_after(values, status_code=status, response_date=date, now=NOW)


@pytest.mark.parametrize(
    ("values", "status", "expected"),
    [
        (["120"], 429, timedelta(seconds=120)),
        (["999999"], 503, timedelta(hours=24)),  # bounded to 24 h
        (["30"], 502, timedelta(seconds=30)),
        (["30"], 504, timedelta(seconds=30)),
        (["0"], 429, timedelta(seconds=1)),  # bounded to 1 s
        (["soon"], 429, None),
        (["-5"], 429, None),
        (["1.5"], 429, None),
        ([], 429, None),
        (["5", "10"], 429, None),  # repeated header
        (["120"], 500, None),  # Retry-After only counts on 429, 502, 503, 504
        (["Fri, 11 Dec 2026 12:02:00 GMT"], 429, timedelta(minutes=2)),
        (["Fri, 11 Dec 2026 11:00:00 GMT"], 429, timedelta(seconds=1)),  # date in the past
    ],
)
def test_parse_retry_after(values: list[str], status: int, expected: timedelta | None) -> None:
    assert retry_after(values, status) == expected


def test_http_date_is_measured_against_the_receivers_date_header() -> None:
    """Receiver clock 10 minutes ahead: the pause it meant is still 2 minutes (design C.5.9)."""
    receiver_now = "Fri, 11 Dec 2026 12:10:00 GMT"
    target = "Fri, 11 Dec 2026 12:12:00 GMT"
    assert retry_after([target], date=receiver_now) == timedelta(minutes=2)


def test_unparseable_date_header_falls_back_to_our_clock() -> None:
    assert retry_after(["Fri, 11 Dec 2026 12:02:00 GMT"], date="garbage") == timedelta(minutes=2)


def test_gate_pause_defaults_to_5_seconds() -> None:
    assert gate_pause(None) == DEFAULT_GATE_PAUSE == timedelta(seconds=5)
    assert gate_pause(timedelta(seconds=120)) == timedelta(seconds=120)
