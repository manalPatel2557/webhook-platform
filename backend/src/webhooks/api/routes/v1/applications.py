"""Routes 10-14 (design C.8.6): applications. `{app}` is an `app_` ID or an external ID."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.applications import AppCreate, AppOut, AppPage, AppPatch
from webhooks.domain.accounts import Principal
from webhooks.domain.applications import Application
from webhooks.services.applications import ApplicationService

router = APIRouter(prefix="/v1/apps", tags=["applications"])

Reader = Annotated[Principal, Depends(authorize("applications:read"))]
Writer = Annotated[Principal, Depends(authorize("applications:write"))]
Pages = Annotated[Cursors, Depends(cursors)]

_LISTING = "apps:created_at_desc"  # what a cursor is bound to (FR-API-02)


def _service(request: Request) -> ApplicationService:
    service: ApplicationService = request.app.state.applications
    return service


Service = Annotated[ApplicationService, Depends(_service)]


def _out(app: Application) -> AppOut:
    return AppOut(
        id=app.id,
        name=app.name,
        external_id=app.external_id,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@router.post("", status_code=201)
async def create_app(body: AppCreate, response: Response, who: Writer, service: Service) -> AppOut:
    app = await service.create(who.tenant_id, body.name, body.external_id)
    response.headers["Location"] = f"/v1/apps/{app.id}"
    return _out(app)


@router.get("")
async def list_apps(
    who: Reader, service: Service, pages: Pages, limit: Limit = 50, cursor: Cursor = None
) -> AppPage:
    apps = await service.list(who.tenant_id, limit + 1, pages.decode(cursor, _LISTING))
    shown, next_cursor = pages.page(apps, limit, _LISTING, lambda a: (a.created_at, a.id))
    return AppPage(data=[_out(a) for a in shown], next_cursor=next_cursor)


@router.get("/{app}")
async def get_app(app: str, who: Reader, service: Service) -> AppOut:
    return _out(await service.get(who.tenant_id, app))


@router.patch("/{app}")
async def update_app(app: str, body: AppPatch, who: Writer, service: Service) -> AppOut:
    updated = await service.update(
        who.tenant_id,
        app,
        name=body.name,
        external_id=body.external_id,
        set_external_id="external_id" in body.model_fields_set,
    )
    return _out(updated)


@router.delete("/{app}", status_code=204)
async def archive_app(app: str, who: Writer, service: Service) -> None:
    await service.archive(who.tenant_id, app)
