"""Routes 5-6 (design C.8.6): read and change the tenant's settings."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from webhooks.api.dependencies import tenant_member
from webhooks.api.schemas.tenant import TenantOut, TenantPatch
from webhooks.domain.accounts import Tenant, TenantMember
from webhooks.services.tenants import TenantService

router = APIRouter(prefix="/v1/tenant", tags=["tenant"])

Member = Annotated[TenantMember, Depends(tenant_member)]


def _service(request: Request) -> TenantService:
    service: TenantService = request.app.state.tenants
    return service


Service = Annotated[TenantService, Depends(_service)]


def _out(tenant: Tenant) -> TenantOut:
    return TenantOut(
        id=tenant.id,
        name=tenant.name,
        status=tenant.status,
        response_capture=tenant.response_capture,
        created_at=tenant.created_at,
    )


@router.get("")
async def get_tenant(member: Member, service: Service) -> TenantOut:
    return _out(await service.get(member))


@router.patch("")
async def update_tenant(body: TenantPatch, member: Member, service: Service) -> TenantOut:
    tenant = await service.update(member, name=body.name, response_capture=body.response_capture)
    return _out(tenant)
