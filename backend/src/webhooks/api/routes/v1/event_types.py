"""Routes 15-18 (design C.8.6): event types, addressed by name."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.event_types import (
    EventTypeCreate,
    EventTypeOut,
    EventTypePage,
    EventTypePatch,
)
from webhooks.domain.accounts import Principal
from webhooks.domain.event_types import EventType
from webhooks.services.event_types import EventTypeService

router = APIRouter(prefix="/v1/event-types", tags=["event types"])

Reader = Annotated[Principal, Depends(authorize("event_types:read"))]
Writer = Annotated[Principal, Depends(authorize("event_types:write"))]
Pages = Annotated[Cursors, Depends(cursors)]


def _service(request: Request) -> EventTypeService:
    service: EventTypeService = request.app.state.event_types
    return service


Service = Annotated[EventTypeService, Depends(_service)]


def _out(event_type: EventType) -> EventTypeOut:
    return EventTypeOut(
        name=event_type.name,
        description=event_type.description,
        archived_at=event_type.archived_at,
        created_at=event_type.created_at,
        schema_=event_type.schema,
    )


@router.post("", status_code=201, responses={200: {"model": EventTypeOut}})
async def create_event_type(
    body: EventTypeCreate, response: Response, who: Writer, service: Service
) -> EventTypeOut:
    created, restored = await service.create(
        who.tenant_id, body.name, body.description, body.schema_
    )
    if restored:
        response.status_code = 200
    response.headers["Location"] = f"/v1/event-types/{created.name}"
    return _out(created)


@router.get("")
async def list_event_types(
    who: Reader,
    service: Service,
    pages: Pages,
    limit: Limit = 50,
    cursor: Cursor = None,
    include_archived: Annotated[bool, Query()] = False,
) -> EventTypePage:
    listing = f"event_types:created_at_desc:archived={include_archived}"  # cursor binding
    found = await service.list(
        who.tenant_id, limit + 1, pages.decode(cursor, listing), include_archived
    )
    shown, next_cursor = pages.page(found, limit, listing, lambda e: (e.created_at, e.name))
    return EventTypePage(data=[_out(e) for e in shown], next_cursor=next_cursor)


@router.patch("/{name}")
async def update_event_type(
    name: str, body: EventTypePatch, who: Writer, service: Service
) -> EventTypeOut:
    sent = body.model_fields_set
    updated = await service.update(
        who.tenant_id,
        name,
        description=body.description,
        set_description="description" in sent,
        schema=body.schema_,
        set_schema="schema_" in sent,
    )
    return _out(updated)


@router.delete("/{name}", status_code=204)
async def archive_event_type(name: str, who: Writer, service: Service) -> None:
    await service.archive(who.tenant_id, name)
