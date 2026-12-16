"""FR-END-06, FR-OPS-07: notice emails carry IDs and the host, never URLs or payloads."""

from datetime import UTC, datetime, timedelta

from webhooks.domain.notices import Notice, render, retry_delay


def test_render_names_the_endpoint_and_what_happened() -> None:
    at = datetime(2026, 12, 16, tzinfo=UTC)
    subject, body = render(
        Notice(1, "ten_1", "ep_1", "app_1", "hooks.example.com", True, 3, at, at, 0)
    )
    assert "ep_1" in subject
    assert "hooks.example.com" in body
    assert "410" in body
    assert "3 message(s)" in body


def test_retry_delays_double() -> None:
    assert [retry_delay(n) for n in (1, 2, 3, 4)] == [timedelta(minutes=m) for m in (1, 2, 4, 8)]
