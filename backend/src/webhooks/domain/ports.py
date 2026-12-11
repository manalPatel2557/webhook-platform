"""Ports: the interfaces services depend on (design C.3).

Adapters in `db/` and `security/` implement these Protocols; entry points build the adapters
and pass them in, and unit tests pass in-memory fakes. Only ports whose shape the design
already fixes are here; each repository port in the C.3 table is added with the service that
first calls it (M3 to M5), so its records are designed against real use. `Clock` is in core.
"""

from typing import Protocol


class UnitOfWork(Protocol):
    """One database transaction. `begin` is the only place the tenant context is set."""

    async def begin(self, tenant_id: str) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class KeyProvider(Protocol):
    """Wraps and unwraps data keys for envelope encryption (FR-SEC-06, NFR-SEC-04)."""

    key_id: str  # the master key new data keys are wrapped with

    async def wrap(self, data_key: bytes) -> bytes: ...

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes: ...
