"""Routes 5-6 and 34 (design C.8.6): read and change the tenant's settings, or delete it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from webhooks.api.dependencies import request_id, tenant_member
from webhooks.api.schemas.tenant import TenantDeletion, TenantOut, TenantPatch
from webhooks.domain.accounts import Tenant, TenantMember
from webhooks.services.tenants import TenantService

router = APIRouter(prefix="/v1/tenant", tags=["tenant"])

Member = Annotated[TenantMember, Depends(tenant_member)]
RequestId = Annotated[str | None, Depends(request_id)]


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
        encrypt_payloads=tenant.encrypt_payloads,
        plan=tenant.plan,
        monthly_message_limit=tenant.monthly_message_limit,
        application_limit=tenant.application_limit,
        endpoint_limit=tenant.endpoint_limit,
    )


@router.get("")
async def get_tenant(member: Member, service: Service) -> TenantOut:
    return _out(await service.get(member))


@router.patch("")
async def update_tenant(body: TenantPatch, member: Member, service: Service) -> TenantOut:
    tenant = await service.update(
        member,
        name=body.name,
        response_capture=body.response_capture,
        encrypt_payloads=body.encrypt_payloads,
    )
    return _out(tenant)


@router.delete("", status_code=202)
async def delete_tenant(member: Member, service: Service, rid: RequestId) -> TenantDeletion:
    """Owner only. Revokes every API key and disables every endpoint now; the worker removes
    all rows except the audit log within 7 days (DB-17, DR-12)."""
    requested = await service.request_deletion(member, rid)
    return TenantDeletion(deletion_requested_at=requested)
