"""Valkey rate limiter (FR-OPS-05, NFR-PERF-05): a fixed-window counter per bucket.

One INCR per request on a pooled connection; the first hit of a window sets its expiry. If
Valkey is unreachable the request is let through and a warning logged: rate limiting
protects capacity, and failing closed would turn a Valkey outage into an API outage.
"""

import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

log = logging.getLogger(__name__)


class ValkeyRateLimiter:
    def __init__(self, url: str) -> None:
        self._redis = Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)

    async def hit(self, bucket: str, limit: int, window: int) -> int | None:
        now = int(time.time())
        start = now - now % window
        key = f"rl:{bucket}:{start}"
        try:
            async with self._redis.pipeline(transaction=False) as pipe:
                pipe.incr(key)
                pipe.expire(key, window, nx=True)
                count, _ = await pipe.execute()
        except RedisError:
            log.warning("Rate limiter unavailable; request allowed")
            return None
        return None if count <= limit else max(1, start + window - now)

    async def close(self) -> None:
        await self._redis.aclose()
