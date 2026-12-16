"""Reading the audit log (FR-OPS-01; RB-1.3 section 6: owners and admins only) and verifying
its hash chain (FR-OPS-02, an operator command)."""

import builtins

from webhooks.core.errors import ForbiddenError
from webhooks.domain.accounts import MANAGERS, TenantMember
from webhooks.domain.audit import GENESIS, StoredAuditEvent, first_break
from webhooks.domain.ports import UnitOfWork


class AuditService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list(
        self, who: TenantMember, limit: int, before: int | None
    ) -> list[StoredAuditEvent]:
        if who.role not in MANAGERS:
            raise ForbiddenError("Only owners and admins can read the audit log.")
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            return await repos.audit.list(limit, before)

    async def verify(self) -> builtins.list[tuple[str, int | None]]:
        """Per tenant, the ID of the first broken event; None where the chain holds.

        A chain whose last link differs from `audit_chain_heads` reports ID 0: events were
        removed from its end.
        """
        async with self._uow.begin() as repos:
            tenants = await repos.maintenance.tenants()
        report: builtins.list[tuple[str, int | None]] = []
        for tenant_id, _ in tenants:
            broken, prev, after = None, GENESIS, 0
            while broken is None:
                async with self._uow.begin(tenant_id=tenant_id) as repos:
                    page = await repos.audit.chain(tenant_id, after, VERIFY_PAGE)
                    head = await repos.audit.head(tenant_id) if len(page) < VERIFY_PAGE else None
                broken, prev = first_break(page, prev)
                if len(page) < VERIFY_PAGE:
                    if broken is None and head is not None and head != prev:
                        broken = 0
                    break
                after = page[-1].id
            report.append((tenant_id, broken))
        return report


VERIFY_PAGE = 1000
