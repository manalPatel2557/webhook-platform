"""Routes 7-9 (design C.8.6): create, list and revoke API keys. Session only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import cursors, request_id, tenant_member
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.api_keys import ApiKeyCreate, ApiKeyCreated, ApiKeyOut, ApiKeyPage
from webhooks.domain.accounts import TenantMember
from webhooks.domain.api_keys import ApiKey
from webhooks.services.api_keys import ApiKeyService

router = APIRouter(prefix="/v1/api-keys", tags=["api keys"])

Member = Annotated[TenantMember, Depends(tenant_member)]
RequestId = Annotated[str | None, Depends(request_id)]
Pages = Annotated[Cursors, Depends(cursors)]

_LISTING = "api_keys:created_at_desc"  # what a cursor is bound to (FR-API-02)


def _service(request: Request) -> ApiKeyService:
    service: ApiKeyService = request.app.state.api_keys
    return service


Service = Annotated[ApiKeyService, Depends(_service)]


def _fields(key: ApiKey) -> dict[str, object]:
    return {
        "id": key.id,
        "name": key.name,
        "prefix": key.prefix,
        "scopes": key.scopes,
        "created_at": key.created_at,
        "last_used_at": key.last_used_at,
        "revoked_at": key.revoked_at,
    }


@router.post("", status_code=201)
async def create_key(
    body: ApiKeyCreate, response: Response, member: Member, service: Service, rid: RequestId
) -> ApiKeyCreated:
    key, full_key = await service.create(member, body.name, body.scopes, rid)
    response.headers["Location"] = f"/v1/api-keys/{key.id}"
    return ApiKeyCreated.model_validate({**_fields(key), "key": full_key})


@router.get("")
async def list_keys(
    member: Member, service: Service, pages: Pages, limit: Limit = 50, cursor: Cursor = None
) -> ApiKeyPage:
    keys = await service.list(member, limit + 1, pages.decode(cursor, _LISTING))
    shown, next_cursor = pages.page(keys, limit, _LISTING, lambda k: (k.created_at, k.id))
    return ApiKeyPage(
        data=[ApiKeyOut.model_validate(_fields(k)) for k in shown], next_cursor=next_cursor
    )


@router.delete("/{key_id}", status_code=204)
async def revoke_key(key_id: str, member: Member, service: Service, rid: RequestId) -> None:
    await service.revoke(member, key_id, rid)
