"""NFR-OBS-01: delivery lag reads the message's creation time from its ULID (DB-01)."""

import time

from webhooks.core.ids import id_time, new_id


def test_id_time_is_the_creation_time_in_milliseconds() -> None:
    before = time.time()
    made = new_id("msg")
    assert before - 0.002 <= id_time(made) <= time.time() + 0.002
