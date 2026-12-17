"""Key providers in front of the cipher (FR-SEC-06).

`CachingKeyProvider` keeps unwrapped data keys in memory for at most 5 minutes, so a short
provider outage does not stop deliveries whose keys were used recently, and each secret is
not sent to the provider on every attempt. `KeyRing` wraps new keys with the primary provider
and unwraps old ones with whichever provider wrapped them (moving from the local file to
OpenBao keeps every existing secret readable).
"""

import time
from collections.abc import Callable, Sequence

from webhooks.domain.ports import KeyProvider

CACHE_SECONDS = 300.0
MAX_ENTRIES = 10_000


class CachingKeyProvider:
    def __init__(
        self,
        inner: KeyProvider,
        ttl: float = CACHE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inner = inner
        self._ttl = ttl
        self._now = clock
        self._cache: dict[tuple[str, bytes], tuple[float, bytes]] = {}
        self.key_id = inner.key_id

    async def wrap(self, data_key: bytes) -> bytes:
        return await self._inner.wrap(data_key)

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        now = self._now()
        hit = self._cache.get((key_id, wrapped))
        if hit is not None and hit[0] > now:
            return hit[1]
        data_key = await self._inner.unwrap(wrapped, key_id)
        if len(self._cache) >= MAX_ENTRIES:  # drop expired entries, then the oldest
            self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
            if len(self._cache) >= MAX_ENTRIES:
                self._cache.pop(next(iter(self._cache)))
        self._cache[(key_id, wrapped)] = (now + self._ttl, data_key)
        return data_key

    def has_cached_keys(self) -> bool:
        """True while at least one unwrapped data key has not yet expired (FR-SEC-06)."""
        now = self._now()
        return any(exp > now for exp, _ in self._cache.values())


class KeyRing:
    def __init__(self, primary: KeyProvider, others: Sequence[KeyProvider] = ()) -> None:
        self._primary = primary
        self._by_id = {p.key_id: p for p in (*others, primary)}
        self.key_id = primary.key_id

    async def wrap(self, data_key: bytes) -> bytes:
        return await self._primary.wrap(data_key)

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        provider = self._by_id.get(key_id)
        if provider is None:
            raise ValueError(f"Data key was wrapped by {key_id}, which is not loaded.")
        return await provider.unwrap(wrapped, key_id)
