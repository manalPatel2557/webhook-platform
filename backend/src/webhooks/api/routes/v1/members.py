"""Members and invitations (FR-AUTH-04): reserved V1.1 routes of C.8.6, plus list and accept.

All need a user session; the tenant comes from X-Tenant-Id, except for accepting, where the
invitation names it. Owners and admins manage members (the service checks the role).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from webhooks.api.dependencies import request_id, session_user, tenant_member
from webhooks.api.schemas.members import (
    InvitationAccept,
    InvitationCreate,
    InvitationCreated,
    InvitationList,
    InvitationOut,
    Joined,
    MemberList,
    MemberOut,
    MemberPatch,
)
from webhooks.domain.accounts import TenantMember
from webhooks.services.members import MemberService

router = APIRouter(prefix="/v1/members", tags=["members"])

Member = Annotated[TenantMember, Depends(tenant_member)]
RequestId = Annotated[str | None, Depends(request_id)]


def _service(request: Request) -> MemberService:
    service: MemberService = request.app.state.members
    return service


Service = Annotated[MemberService, Depends(_service)]


@router.get("")
async def list_members(who: Member, service: Service) -> MemberList:
    found = await service.members(who)
    return MemberList(
        data=[MemberOut(user_id=m.user_id, email=m.email, role=m.role) for m in found]
    )


@router.get("/invitations")
async def list_invitations(who: Member, service: Service) -> InvitationList:
    return InvitationList(
        data=[
            InvitationOut(id=i.id, email=i.email, role=i.role, expires_at=i.expires_at)
            for i in await service.invitations(who)
        ]
    )


@router.post("/invitations", status_code=201)
async def invite(
    body: InvitationCreate, who: Member, service: Service, rid: RequestId
) -> InvitationCreated:
    invitation, token = await service.invite(who, body.email, body.role, rid)
    return InvitationCreated(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
        token=token,
    )


@router.delete("/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    invitation_id: str, who: Member, service: Service, rid: RequestId
) -> None:
    await service.revoke_invitation(who, invitation_id, rid)


@router.post("/invitations/accept")
async def accept_invitation(
    body: InvitationAccept,
    user_id: Annotated[str, Depends(session_user)],
    service: Service,
) -> Joined:
    member = await service.accept(user_id, body.token)
    return Joined(tenant_id=member.tenant_id, role=member.role)


@router.patch("/{user_id}", status_code=204)
async def change_role(
    user_id: str, body: MemberPatch, who: Member, service: Service, rid: RequestId
) -> None:
    await service.set_role(who, user_id, body.role, rid)


@router.delete("/{user_id}", status_code=204)
async def remove_member(user_id: str, who: Member, service: Service, rid: RequestId) -> None:
    await service.remove(who, user_id, rid)
