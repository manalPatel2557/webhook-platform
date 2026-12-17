"""Routes 19-26 (design C.8.6): an application's endpoints and their signing secrets."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import authorize, cursors, request_id
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.endpoints import (
    EndpointCreate,
    EndpointOut,
    EndpointPage,
    EndpointPatch,
    KafkaEndpointCreate,
    S3EndpointCreate,
    SecretOut,
    SecretReveal,
    SecretRotate,
)
from webhooks.domain.accounts import Principal
from webhooks.domain.endpoints import MASK, Endpoint
from webhooks.domain.secrets import SecretVersion, format_public_key, format_secret
from webhooks.services.endpoints import EndpointService

router = APIRouter(prefix="/v1/apps/{app}/endpoints", tags=["endpoints"])

Reader = Annotated[Principal, Depends(authorize("endpoints:read"))]
Writer = Annotated[Principal, Depends(authorize("endpoints:write"))]
Revealer = Annotated[Principal, Depends(authorize("secrets:reveal"))]
Pages = Annotated[Cursors, Depends(cursors)]
RequestId = Annotated[str | None, Depends(request_id)]


def _service(request: Request) -> EndpointService:
    service: EndpointService = request.app.state.endpoints
    return service


Service = Annotated[EndpointService, Depends(_service)]


def _out(endpoint: Endpoint) -> EndpointOut:
    masked = {name: MASK for name in endpoint.header_names}  # values never leave (FR-END-08)
    return EndpointOut.model_validate({**asdict(endpoint), "headers": masked})


@router.post("", status_code=201)
async def create_endpoint(
    app: str, body: EndpointCreate, response: Response, who: Writer, service: Service
) -> EndpointOut:
    dest_cfg = None
    url = body.url
    if isinstance(body, S3EndpointCreate):
        dest_cfg = body.s3.model_dump()
    elif isinstance(body, KafkaEndpointCreate):
        dest_cfg = body.kafka.model_dump()
        url = body.url or f"kafka://{body.kafka.brokers[0]}/{body.kafka.topic}"
    assert url is not None
    created = await service.create(
        who.tenant_id,
        app,
        url,
        body.description,
        body.filters,
        body.max_in_flight,
        body.rate_limit,
        body.headers,
        body.ordered,
        body.transform,
        kind=body.kind,
        destination_config=dest_cfg,
    )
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
        max_in_flight=body.max_in_flight,
        rate_limit=body.rate_limit,
        set_rate_limit="rate_limit" in body.model_fields_set,
        headers=body.headers,
        set_headers="headers" in body.model_fields_set,
        ordered=body.ordered,
        transform=body.transform,
        set_transform="transform" in body.model_fields_set,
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


@router.get("/{endpoint_id}/secret")
async def reveal_secret(
    app: str, endpoint_id: str, who: Revealer, service: Service, rid: RequestId
) -> SecretReveal:
    """Each active secret version. Every call is written to the audit log (FR-SEC-03)."""
    revealed = await service.reveal(who, app, endpoint_id, rid)
    return SecretReveal(data=[_secret(v, shown) for v, shown in revealed])


@router.post("/{endpoint_id}/secret/rotate")
async def rotate_secret(
    app: str,
    endpoint_id: str,
    who: Revealer,
    service: Service,
    rid: RequestId,
    body: SecretRotate | None = None,
) -> SecretOut:
    """New secret version; older ones keep signing for 24 hours (FR-SEC-02, FR-SEC-07)."""
    scheme = body.scheme if body else None
    version, shown = await service.rotate(who, app, endpoint_id, scheme, rid)
    return _secret(version, shown)


def _secret(v: SecretVersion, shown: bytes) -> SecretOut:
    v2a = v.public_key is not None
    return SecretOut(
        version=v.version,
        scheme=v.scheme,
        secret=None if v2a else format_secret(shown),
        public_key=format_public_key(shown) if v2a else None,
        valid_until=v.valid_until,
    )
