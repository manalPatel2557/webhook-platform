"""GET /v1/audit-events (FR-OPS-01): owners and admins read the tenant's hash-chained log."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from webhooks.api.dependencies import tenant_member
from webhooks.api.pagination import Limit
from webhooks.api.schemas.v11 import AuditEventOut, AuditEventPage
from webhooks.domain.accounts import TenantMember
from webhooks.services.audit import AuditService

router = APIRouter(prefix="/v1/audit-events", tags=["audit"])


def _service(request: Request) -> AuditService:
    service: AuditService = request.app.state.audit
    return service


@router.get("")
async def list_audit_events(
    who: Annotated[TenantMember, Depends(tenant_member)],
    service: Annotated[AuditService, Depends(_service)],
    limit: Limit = 50,
    before: Annotated[int | None, Query(ge=1, description="next_before of the last page")] = None,
) -> AuditEventPage:
    found = await service.list(who, limit + 1, before)
    shown = found[:limit]
    return AuditEventPage(
        data=[
            AuditEventOut(
                id=e.id,
                occurred_at=e.occurred_at,
                actor_type=e.event.actor_type,
                actor_id=e.event.actor_id,
                action=e.event.action,
                target_type=e.event.target_type,
                target_id=e.event.target_id,
                request_id=e.event.request_id,
                hash=e.hash.hex() if e.hash else None,
            )
            for e in shown
        ],
        next_before=shown[-1].id if len(found) > limit else None,
    )
