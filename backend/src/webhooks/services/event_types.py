"""Register, list, describe and archive event types (routes 15-18, FR-APP-02, DB-02)."""

from webhooks.core.clock import Clock
from webhooks.core.errors import NotFoundError
from webhooks.domain.event_types import EventType
from webhooks.domain.ports import After, UnitOfWork

_MISSING = "Event type not found."


class EventTypeService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def create(self, tenant_id: str, name: str, description: str | None) -> EventType:
        event_type = EventType(name, description, None, self._clock.now())
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.event_types.add(event_type)  # ConflictError if the name is taken
        return event_type

    async def list(
        self, tenant_id: str, limit: int, after: After, include_archived: bool
    ) -> list[EventType]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.event_types.list(limit, after, include_archived)

    async def describe(self, tenant_id: str, name: str, description: str | None) -> EventType:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            updated = await repos.event_types.set_description(name, description)
        if updated is None:
            raise NotFoundError(_MISSING)
        return updated

    async def archive(self, tenant_id: str, name: str) -> None:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            if not await repos.event_types.archive(name):
                raise NotFoundError(_MISSING)
