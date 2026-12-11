"""Signed cursors (FR-API-02, C.8.4, threat T18)."""

from datetime import UTC, datetime, timedelta

import pytest

from webhooks.api.pagination import Cursors
from webhooks.core.errors import CursorMismatchError, InvalidCursorError

_AT = datetime(2026, 12, 10, 13, 5, 9, 123456, tzinfo=UTC)


class _Clock:
    def __init__(self) -> None:
        self.at = _AT

    def now(self) -> datetime:
        return self.at


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
def cursors(clock: _Clock) -> Cursors:
    return Cursors(b"k" * 32, clock)


def test_a_cursor_returns_its_exact_position(cursors: Cursors) -> None:
    cursor = cursors.encode((_AT, "app_1"), "apps")
    assert cursors.decode(cursor, "apps") == (_AT, "app_1")
    assert cursors.decode(None, "apps") is None


@pytest.mark.parametrize("bad", ["", "abc", "a.b.c", "!!.!!", "eyJ2IjoxfQ.AAAA"])
def test_malformed_or_forged_cursors_are_invalid(cursors: Cursors, bad: str) -> None:
    with pytest.raises(InvalidCursorError):
        cursors.decode(bad, "apps")


def test_a_cursor_signed_with_another_key_is_invalid(cursors: Cursors, clock: _Clock) -> None:
    foreign = Cursors(b"x" * 32, clock).encode((_AT, "app_1"), "apps")
    with pytest.raises(InvalidCursorError):
        cursors.decode(foreign, "apps")


def test_a_cursor_from_another_list_is_a_mismatch(cursors: Cursors) -> None:
    with pytest.raises(CursorMismatchError):
        cursors.decode(cursors.encode((_AT, "app_1"), "apps"), "api_keys")


def test_cursors_expire_after_24_hours(cursors: Cursors, clock: _Clock) -> None:
    clock.at = _AT.replace(microsecond=0)  # issue times are whole seconds
    cursor = cursors.encode((_AT, "app_1"), "apps")
    clock.at += timedelta(hours=24)
    assert cursors.decode(cursor, "apps") == (_AT, "app_1")
    clock.at += timedelta(seconds=1)
    with pytest.raises(InvalidCursorError):
        cursors.decode(cursor, "apps")


def test_page_cuts_the_probe_row_and_points_past_the_last_shown(cursors: Cursors) -> None:
    rows = [(_AT - timedelta(seconds=i), f"app_{i}") for i in range(3)]
    shown, cursor = cursors.page(rows, 2, "apps", lambda r: r)
    assert shown == rows[:2]
    assert cursor is not None
    assert cursors.decode(cursor, "apps") == rows[1]
    assert cursors.page(rows, 3, "apps", lambda r: r) == (rows, None)
