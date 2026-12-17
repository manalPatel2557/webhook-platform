"""Readiness of a process's dependencies (FR-OPS-03, route 33).

The API needs PostgreSQL; the worker needs PostgreSQL and the key provider. Opening a
transaction proves the database answers; sealing a throwaway value proves the key provider
wraps keys. Each check names what failed and never says why (no hosts or errors leak).
"""

import asyncio

from webhooks.domain.ports import SecretCipher, UnitOfWork

TIMEOUT = 3.0  # seconds per dependency, so a hung database cannot hang the probe


class HealthService:
    def __init__(self, uow: UnitOfWork, cipher: SecretCipher | None = None) -> None:
        self._uow = uow
        self._cipher = cipher

    async def failing(self) -> list[str]:
        """The dependencies that are down; empty when the process is ready."""
        down = []
        try:
            async with asyncio.timeout(TIMEOUT), self._uow.begin():
                pass
        except Exception:
            down.append("postgres")
        if self._cipher is not None:
            try:
                async with asyncio.timeout(TIMEOUT):
                    await self._cipher.seal(b"readyz", b"readyz")
            except Exception:
                if not self._cipher.has_cached_key():
                    down.append("key_provider")
        return down
