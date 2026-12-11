"""DB-01 and DR-02: prefixed ULIDs."""

import re
import time

from webhooks.core.ids import _CROCKFORD, new_id

_ULID = re.compile(r"msg_[0-9A-HJKMNP-TV-Z]{26}")


def _ms(ulid_part: str) -> int:
    # 10 characters carry 50 bits; the top 2 are always 0, so this is the 48-bit time
    return int("".join(f"{_CROCKFORD.index(c):05b}" for c in ulid_part[:10]), 2)


def test_format_and_no_dot() -> None:
    value = new_id("msg")
    assert _ULID.fullmatch(value)
    assert "." not in value


def test_time_part_is_now_in_milliseconds() -> None:
    before = time.time_ns() // 1_000_000
    value = new_id("msg")
    after = time.time_ns() // 1_000_000
    assert before <= _ms(value[4:]) <= after


def test_ids_sort_by_creation_time() -> None:
    first = new_id("msg")
    time.sleep(0.002)
    assert new_id("msg") > first


def test_ids_are_unique() -> None:
    assert len({new_id("job") for _ in range(10_000)}) == 10_000
