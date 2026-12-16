"""FR-OPS-05: the Valkey limiter counts per fixed window and fails open when Valkey is down."""

import logging
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from webhooks.integrations import valkey
from webhooks.integrations.valkey import ValkeyRateLimiter


class _Pipe:
    def __init__(self, count: int | None) -> None:
        self.count = count  # None: Valkey is down
        self.calls: list[tuple[Any, ...]] = []

    async def __aenter__(self) -> "_Pipe":
        return self

    async def __aexit__(self, *exc: object) -> None:
        pass

    def incr(self, key: str) -> None:
        self.calls.append(("incr", key))

    def expire(self, key: str, seconds: int, nx: bool) -> None:
        self.calls.append(("expire", key, seconds, nx))

    async def execute(self) -> list[Any]:
        if self.count is None:
            raise RedisConnectionError("down")
        return [self.count, True]


def _limiter(monkeypatch: pytest.MonkeyPatch, pipe: _Pipe) -> ValkeyRateLimiter:
    monkeypatch.setattr(valkey.time, "time", lambda: 1_000_045.0)  # window 1_000_020..080
    limiter = ValkeyRateLimiter("redis://localhost:6379")  # connects lazily: nothing opened
    monkeypatch.setattr(limiter._redis, "pipeline", lambda transaction: pipe)
    return limiter


async def test_under_the_limit_passes_and_the_first_hit_sets_the_expiry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipe = _Pipe(count=5)
    assert await _limiter(monkeypatch, pipe).hit("ip:1", 5, 60) is None
    assert pipe.calls == [("incr", "rl:ip:1:1000020"), ("expire", "rl:ip:1:1000020", 60, True)]


async def test_over_the_limit_returns_seconds_to_the_next_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert await _limiter(monkeypatch, _Pipe(count=6)).hit("ip:1", 5, 60) == 35


async def test_valkey_down_lets_the_request_through_with_a_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=valkey.__name__):
        assert await _limiter(monkeypatch, _Pipe(count=None)).hit("ip:1", 5, 60) is None
    assert "Rate limiter unavailable" in caplog.text
