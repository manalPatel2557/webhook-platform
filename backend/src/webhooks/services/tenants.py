"""Tenant settings (routes 5-6, FR-LOG-02)."""

from webhooks.core.errors import ForbiddenError, NotFoundError
from webhooks.domain.accounts import Tenant, TenantMember
from webhooks.domain.ports import UnitOfWork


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
        self, member: TenantMember, *, name: str | None, response_capture: bool | None
    ) -> Tenant:
        if member.role != "owner":
            raise ForbiddenError("Only the tenant owner can change its settings.")
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            await repos.tenants.update_settings(
                member.tenant_id, name=name, response_capture=response_capture
            )
        return await self.get(member)
