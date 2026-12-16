"""Members, roles and invitations (FR-AUTH-04, RB-1.3 section 6).

Owners and admins invite by email with a role and manage members. Only an owner may grant
or take away the owner role, and a tenant always keeps at least one owner. The invitation
token (`whi_` + 32 random bytes) is shown once; only its SHA-256 is stored. Accepting needs
a session of the user whose email was invited. Every change is audited (FR-OPS-01).
"""

import secrets

from webhooks.core.clock import Clock
from webhooks.core.errors import ConflictError, ForbiddenError, NotFoundError
from webhooks.core.ids import new_id
from webhooks.domain.accounts import (
    INVITATION_LIFETIME,
    INVITATION_PREFIX,
    MANAGERS,
    Invitation,
    Member,
    TenantMember,
    normalise_email,
)
from webhooks.domain.audit import AuditEvent
from webhooks.domain.ports import Repositories, UnitOfWork
from webhooks.services.auth import hash_token


def _manager(who: TenantMember) -> None:
    if who.role not in MANAGERS:
        raise ForbiddenError("Only owners and admins manage members.")


def _may_touch_owner(who: TenantMember, *roles: str | None) -> None:
    if "owner" in roles and who.role != "owner":
        raise ForbiddenError("Only an owner can grant or remove the owner role.")


class MemberService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def members(self, who: TenantMember) -> list[Member]:
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            return await repos.invitations.members()

    async def invitations(self, who: TenantMember) -> list[Invitation]:
        _manager(who)
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            return await repos.invitations.list_open(self._clock.now())

    async def invite(
        self, who: TenantMember, email: str, role: str, request_id: str | None
    ) -> tuple[Invitation, str]:
        """The invitation and its token, shown once."""
        _manager(who)
        _may_touch_owner(who, role)
        token = INVITATION_PREFIX + secrets.token_urlsafe(32)
        invitation = Invitation(
            who.tenant_id,
            new_id("inv"),
            normalise_email(email),
            role,
            self._clock.now() + INVITATION_LIFETIME,
        )
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            await repos.invitations.add(invitation, hash_token(token), who.user_id)
            await _audit(repos, who, "member.invited", "invitation", invitation.id, request_id)
        return invitation, token

    async def revoke_invitation(
        self, who: TenantMember, invitation_id: str, request_id: str | None
    ) -> None:
        _manager(who)
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            if not await repos.invitations.revoke(invitation_id):
                raise NotFoundError("Invitation not found.")
            await _audit(repos, who, "invitation.revoked", "invitation", invitation_id, request_id)

    async def accept(self, user_id: str, token: str) -> TenantMember:
        """The signed-in user joins the tenant, if the invitation names their email."""
        async with self._uow.begin(user_id=user_id) as repos:
            invitation = await repos.invitations.lookup(hash_token(token))
            user = await repos.users.get(user_id)
        if (
            invitation is None
            or user is None
            or invitation.email != user.email
            or invitation.accepted_at is not None
            or invitation.revoked_at is not None
            or invitation.expires_at <= self._clock.now()
        ):
            raise NotFoundError("Invitation not found, used, revoked or expired.")
        async with self._uow.begin(tenant_id=invitation.tenant_id) as repos:
            if await repos.memberships.role_of(user_id, invitation.tenant_id) is not None:
                raise ConflictError("You are already a member of this tenant.")
            if not await repos.invitations.accept(invitation.id):
                raise NotFoundError("Invitation not found, used, revoked or expired.")
            await repos.memberships.add(invitation.tenant_id, user_id, invitation.role)
            member = TenantMember(user_id, invitation.tenant_id, invitation.role)
            await _audit(repos, member, "member.joined", "user", user_id, None)
        return member

    async def set_role(
        self, who: TenantMember, user_id: str, role: str, request_id: str | None
    ) -> None:
        _manager(who)
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            roles = await repos.invitations.lock_members()
            if user_id not in roles:
                raise NotFoundError("Member not found.")
            _may_touch_owner(who, role, roles[user_id])
            _keeps_an_owner(roles, user_id, role)
            await repos.invitations.set_role(user_id, role)
            await _audit(repos, who, "member.role_changed", "user", user_id, request_id)

    async def remove(self, who: TenantMember, user_id: str, request_id: str | None) -> None:
        if user_id != who.user_id:  # anyone may leave; removing others needs a manager
            _manager(who)
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            roles = await repos.invitations.lock_members()
            if user_id not in roles:
                raise NotFoundError("Member not found.")
            if user_id != who.user_id:
                _may_touch_owner(who, roles[user_id])
            _keeps_an_owner(roles, user_id, None)
            await repos.invitations.remove(user_id)
            await _audit(repos, who, "member.removed", "user", user_id, request_id)


def _keeps_an_owner(roles: dict[str, str], user_id: str, new_role: str | None) -> None:
    after = {**roles, user_id: new_role}
    if "owner" not in after.values():
        raise ConflictError("A tenant needs at least one owner.")


async def _audit(
    repos: Repositories,
    who: TenantMember,
    action: str,
    target_type: str,
    target_id: str,
    request_id: str | None,
) -> None:
    await repos.audit.append(
        AuditEvent(who.tenant_id, "user", who.user_id, action, target_type, target_id, request_id)
    )
