"""What RECORD writes for each outcome (design C.5.6, C.6.1, C.6.2)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from webhooks.domain.delivery import ENDPOINT_DISABLED, ENDPOINT_GONE, Decision, Outcome, decide
from webhooks.domain.delivery_state import JobStatus
from webhooks.domain.retry_classes import ErrorClass, RetryClass, parse_retry_class_table

TABLE = parse_retry_class_table(
    (Path(__file__).parents[3] / "config" / "retry_classes.toml").read_text()
)
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


def _decide(outcome: Outcome, attempt: int = 1, short: int = 0, enabled: bool = True) -> Decision:
    return decide(
        outcome,
        attempt_count=attempt,
        short_failures=short,
        endpoint_enabled=enabled,
        table=TABLE,
        now=NOW,
        jitter=lambda: 0.0,
    )


def _http(code: int, *retry_after: str) -> Outcome:
    return Outcome(10, ErrorClass.HTTP, code, retry_after)


def test_2xx_succeeds_and_resets_the_short_streak() -> None:
    decision = _decide(Outcome(10, status_code=204), short=2)
    assert (decision.status, decision.short_failures, decision.delay) == (
        JobStatus.SUCCEEDED,
        0,
        None,
    )


def test_500_retries_on_the_long_schedule() -> None:
    decision = _decide(_http(500), attempt=3)
    assert (decision.status, decision.retry_class) == (JobStatus.RETRYING, RetryClass.LONG)
    assert decision.delay == timedelta(minutes=30)
    assert decision.gate_pause is None


def test_429_pauses_the_endpoint_for_retry_after() -> None:
    decision = _decide(_http(429, "120"))
    assert decision.delay == decision.gate_pause == timedelta(seconds=120)
    assert _decide(_http(429)).gate_pause == timedelta(seconds=5)  # no usable Retry-After


def test_410_cancels_and_disables() -> None:
    decision = _decide(_http(410))
    assert (decision.status, decision.cancel_reason, decision.gone) == (
        JobStatus.CANCELLED,
        ENDPOINT_GONE,
        True,
    )


def test_any_failure_on_a_disabled_endpoint_cancels() -> None:
    for outcome in (_http(500), _http(410), Outcome(10, ErrorClass.TIMEOUT)):
        decision = _decide(outcome, enabled=False)
        assert (decision.status, decision.cancel_reason, decision.gone) == (
            JobStatus.CANCELLED,
            ENDPOINT_DISABLED,
            False,
        )
    assert _decide(Outcome(10, status_code=200), enabled=False).status is JobStatus.SUCCEEDED


def test_dead_after_ssrf_block_third_short_failure_or_tenth_attempt() -> None:
    assert _decide(Outcome(5, ErrorClass.SSRF_BLOCKED)).status is JobStatus.DEAD
    assert _decide(_http(404), attempt=3, short=2).status is JobStatus.DEAD
    assert _decide(Outcome(5, ErrorClass.CONNECT), attempt=10).status is JobStatus.DEAD


def test_which_failures_count_for_the_breaker() -> None:
    """FR-DEL-07: network, DNS, TLS, timeout and 5xx count; 429, 3xx, other 4xx do not."""
    from webhooks.domain.delivery import counts_for_breaker
    from webhooks.domain.retry_classes import ErrorClass as E

    counting = [Outcome(1, e) for e in (E.DNS, E.CONNECT, E.TLS, E.TIMEOUT)]
    counting += [Outcome(1, E.HTTP, 500), Outcome(1, E.HTTP, 503)]
    neutral = [Outcome(1, E.HTTP, c) for c in (429, 404, 400)]
    neutral += [Outcome(1, E.REDIRECT, 302), Outcome(1, E.SSRF_BLOCKED), Outcome(1, None, 200)]
    assert all(counts_for_breaker(o) for o in counting)
    assert not any(counts_for_breaker(o) for o in neutral)
