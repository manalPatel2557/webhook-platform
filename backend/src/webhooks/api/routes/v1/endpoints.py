"""Routes 19-25 (design C.8.6): an application's endpoints."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.endpoints import EndpointCreate, EndpointOut, EndpointPage, EndpointPatch
from webhooks.domain.accounts import Principal
from webhooks.domain.endpoints import Endpoint
from webhooks.services.endpoints import EndpointService

router = APIRouter(prefix="/v1/apps/{app}/endpoints", tags=["endpoints"])

Reader = Annotated[Principal, Depends(authorize("endpoints:read"))]
Writer = Annotated[Principal, Depends(authorize("endpoints:write"))]
Pages = Annotated[Cursors, Depends(cursors)]


def _service(request: Request) -> EndpointService:
    service: EndpointService = request.app.state.endpoints
    return service


Service = Annotated[EndpointService, Depends(_service)]


def _out(endpoint: Endpoint) -> EndpointOut:
    return EndpointOut.model_validate(asdict(endpoint))


@router.post("", status_code=201)
async def create_endpoint(
    app: str, body: EndpointCreate, response: Response, who: Writer, service: Service
) -> EndpointOut:
    created = await service.create(who.tenant_id, app, body.url, body.description, body.filters)
    response.headers["Location"] = f"/v1/apps/{created.application_id}/endpoints/{created.id}"
    return _out(created)


@router.get("")
async def list_endpoints(
    app: str, who: Reader, service: Service, pages: Pages, limit: Limit = 50, cursor: Cursor = None
) -> EndpointPage:
    listing = f"endpoints:{app}:created_at_desc"  # a cursor works only for the same app
    found = await service.list(who.tenant_id, app, limit + 1, pages.decode(cursor, listing))
    shown, next_cursor = pages.page(found, limit, listing, lambda e: (e.created_at, e.id))
    return EndpointPage(data=[_out(e) for e in shown], next_cursor=next_cursor)


@router.get("/{endpoint_id}")
async def get_endpoint(app: str, endpoint_id: str, who: Reader, service: Service) -> EndpointOut:
    return _out(await service.get(who.tenant_id, app, endpoint_id))


@router.patch("/{endpoint_id}")
async def update_endpoint(
    app: str, endpoint_id: str, body: EndpointPatch, who: Writer, service: Service
) -> EndpointOut:
    updated = await service.update(
        who.tenant_id,
        app,
        endpoint_id,
        url=body.url,
        description=body.description,
        set_description="description" in body.model_fields_set,
        filters=body.filters,
    )
    return _out(updated)


@router.post("/{endpoint_id}/disable")
async def disable_endpoint(
    app: str, endpoint_id: str, who: Writer, service: Service
) -> EndpointOut:
    return _out(await service.disable(who.tenant_id, app, endpoint_id))


@router.post("/{endpoint_id}/enable")
async def enable_endpoint(app: str, endpoint_id: str, who: Writer, service: Service) -> EndpointOut:
    return _out(await service.enable(who.tenant_id, app, endpoint_id))


@router.delete("/{endpoint_id}", status_code=204)
async def delete_endpoint(app: str, endpoint_id: str, who: Writer, service: Service) -> None:
    await service.delete(who.tenant_id, app, endpoint_id)
