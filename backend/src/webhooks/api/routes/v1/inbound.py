"""Inbound webhook source management and unauthenticated ingest route (FR-INB-01 to FR-INB-03)."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.errors import error_response
from webhooks.api.json_body import parse_json_body
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.inbound import (
    InboundSourceCreate,
    InboundSourceCreatedOut,
    InboundSourceOut,
    InboundSourcePage,
    InboundSourcePatch,
)
from webhooks.api.schemas.messages import MessageAccepted
from webhooks.core.errors import BadRequestError, PayloadTooLargeError
from webhooks.domain.accounts import Principal
from webhooks.domain.inbound import InboundSource
from webhooks.domain.messages import MAX_BODY_BYTES
from webhooks.services.inbound import InboundService

router = APIRouter(tags=["inbound"])
ingest_router = APIRouter(tags=["inbound"])

Reader = Annotated[Principal, Depends(authorize("applications:read"))]
Writer = Annotated[Principal, Depends(authorize("applications:write"))]
Pages = Annotated[Cursors, Depends(cursors)]


def _service(request: Request) -> InboundService:
    service: InboundService = request.app.state.inbound
    return service


Service = Annotated[InboundService, Depends(_service)]


def _out(source: InboundSource) -> InboundSourceOut:
    return InboundSourceOut(
        id=source.id,
        application_id=source.application_id,
        name=source.name,
        event_type=source.event_type,
        scheme=source.scheme,
        header_name=source.header_name,
        encoding=source.encoding,
        enabled=source.enabled,
        ingest_url=f"/v1/in/{source.id}",
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


@router.post("/v1/apps/{app}/inbound-sources", status_code=201)
async def create_inbound_source(
    app: str, body: InboundSourceCreate, response: Response, who: Writer, service: Service
) -> InboundSourceCreatedOut:
    created, secret = await service.create(
        who.tenant_id,
        app,
        name=body.name,
        event_type=body.event_type,
        scheme=body.scheme,
        header_name=body.header_name,
        encoding=body.encoding,
        secret=body.secret,
    )
    response.headers["Location"] = f"/v1/apps/{created.application_id}/inbound-sources/{created.id}"
    return InboundSourceCreatedOut(**_out(created).model_dump(), secret=secret)


@router.get("/v1/apps/{app}/inbound-sources")
async def list_inbound_sources(
    app: str, who: Reader, service: Service, pages: Pages, limit: Limit = 50, cursor: Cursor = None
) -> InboundSourcePage:
    listing = f"inbound_sources:{app}:created_at_desc"
    found = await service.list(who.tenant_id, app, limit + 1, pages.decode(cursor, listing))
    shown, next_cursor = pages.page(found, limit, listing, lambda s: (s.created_at, s.id))
    return InboundSourcePage(data=[_out(s) for s in shown], next_cursor=next_cursor)


@router.get("/v1/apps/{app}/inbound-sources/{source_id}")
async def get_inbound_source(
    app: str, source_id: str, who: Reader, service: Service
) -> InboundSourceOut:
    return _out(await service.get(who.tenant_id, app, source_id))


@router.patch("/v1/apps/{app}/inbound-sources/{source_id}")
async def update_inbound_source(
    app: str, source_id: str, body: InboundSourcePatch, who: Writer, service: Service
) -> InboundSourceOut:
    updated = await service.update(
        who.tenant_id,
        app,
        source_id,
        name=body.name,
        event_type=body.event_type,
        scheme=body.scheme,
        header_name=body.header_name,
        encoding=body.encoding,
        enabled=body.enabled,
        secret=body.secret,
    )
    return _out(updated)


@router.delete("/v1/apps/{app}/inbound-sources/{source_id}", status_code=204)
async def delete_inbound_source(app: str, source_id: str, who: Writer, service: Service) -> None:
    await service.delete(who.tenant_id, app, source_id)


_INBOUND_BODY = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": {"type": "object"}}},
    }
}


@ingest_router.post(
    "/v1/in/{source_id}",
    status_code=202,
    response_model=MessageAccepted,
    openapi_extra=_INBOUND_BODY,
)
async def ingest_inbound(
    source_id: str, request: Request, response: Response, service: Service
) -> Response | MessageAccepted:
    """Unauthenticated inbound webhook ingestion (FR-INB-01 to FR-INB-03)."""
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        return error_response(request, "unsupported_media_type", "Send application/json.")
    # shortcut: the whole body is read before this check; the proxy caps it first (M7)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise PayloadTooLargeError(f"The request is above {MAX_BODY_BYTES} bytes.")
    source, sender_msg_id = await service.verify(source_id, dict(request.headers), raw)
    request.state.tenant_id = source.tenant_id
    parsed = parse_json_body(raw, MAX_BODY_BYTES)
    if not isinstance(parsed, dict):
        raise BadRequestError("Inbound payload must be a JSON object.")
    accepted, replayed = await service.ingest(source, sender_msg_id, parsed)
    request.state.message_id = accepted.id
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return MessageAccepted.model_validate(asdict(accepted))
