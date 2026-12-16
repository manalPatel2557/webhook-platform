"""Tenant settings and deletion (routes 5-6 and 34; FR-LOG-02, DB-17, DR-12)."""

from datetime import datetime

from webhooks.core.errors import ForbiddenError, NotFoundError
from webhooks.domain.accounts import Tenant, TenantMember
from webhooks.domain.audit import AuditEvent
from webhooks.domain.ports import UnitOfWork
from webhooks.services.endpoints import disable_and_cancel


class TenantService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def get(self, member: TenantMember) -> Tenant:
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            tenant = await repos.tenants.get(member.tenant_id)
        if tenant is None:  # deleted between the membership check and now
            raise NotFoundError("Tenant not found.")
        return tenant

    async def update(
        self,
        member: TenantMember,
        *,
        name: str | None,
        response_capture: bool | None,
        encrypt_payloads: bool | None = None,
    ) -> Tenant:
        if member.role != "owner":
            raise ForbiddenError("Only the tenant owner can change its settings.")
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            await repos.tenants.update_settings(
                member.tenant_id,
                name=name,
                response_capture=response_capture,
                encrypt_payloads=encrypt_payloads,
            )
        return await self.get(member)

    async def request_deletion(self, member: TenantMember, request_id: str | None) -> datetime:
        """DB-17: one transaction stops the tenant; the worker removes its rows later. From
        here its keys fail with 401, its members get 403, and nothing new is delivered."""
        if member.role != "owner":
            raise ForbiddenError("Only the tenant owner can delete it.")
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            requested = await repos.tenants.request_deletion(member.tenant_id)
            if requested is None:  # already being deleted by a concurrent request
                raise NotFoundError("Tenant not found.")
            await repos.api_keys.revoke_all()
            await disable_and_cancel(repos, await repos.endpoints.disable_every("tenant_deleted"))
            await repos.audit.append(
                AuditEvent(
                    member.tenant_id,
                    "user",
                    member.user_id,
                    "tenant.deletion_requested",
                    "tenant",
                    member.tenant_id,
                    request_id,
                )
            )
        return requested
