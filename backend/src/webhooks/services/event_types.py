"""Register, list, update and archive event types (routes 15-18, FR-APP-02, FR-APP-03)."""

from webhooks.core.clock import Clock
from webhooks.core.errors import FieldError, NotFoundError
from webhooks.domain.event_types import EventType
from webhooks.domain.ports import After, UnitOfWork
from webhooks.services.json_schema import schema_problem

_MISSING = "Event type not found."


class EventTypeService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def create(
        self,
        tenant_id: str,
        name: str,
        description: str | None,
        schema: dict[str, object] | None = None,
    ) -> EventType:
        _check(schema)
        event_type = EventType(name, description, None, self._clock.now(), schema)
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.event_types.add(event_type)  # ConflictError if the name is taken
        return event_type

    async def list(
        self, tenant_id: str, limit: int, after: After, include_archived: bool
    ) -> list[EventType]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.event_types.list(limit, after, include_archived)

    async def update(
        self,
        tenant_id: str,
        name: str,
        *,
        description: str | None,
        set_description: bool,
        schema: dict[str, object] | None = None,
        set_schema: bool = False,
    ) -> EventType:
        """Change the fields that were sent; a null schema removes it (FR-APP-03)."""
        _check(schema)
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            updated = await repos.event_types.update(
                name,
                description=description,
                set_description=set_description,
                schema=schema,
                set_schema=set_schema,
            )
        if updated is None:
            raise NotFoundError(_MISSING)
        return updated

    async def archive(self, tenant_id: str, name: str) -> None:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            if not await repos.event_types.archive(name):
                raise NotFoundError(_MISSING)


def _check(schema: dict[str, object] | None) -> None:
    problem = None if schema is None else schema_problem(schema)
    if problem is not None:
        detail = {"field": "schema", "code": "invalid_schema", "message": problem}
        raise FieldError(problem, [detail])
