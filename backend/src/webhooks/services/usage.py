"""Read daily usage and plan limits for a date range (FR-BIL-01 to FR-BIL-03)."""

from datetime import UTC, date, timedelta

from webhooks.core.clock import Clock
from webhooks.core.errors import BadRequestError, ForbiddenError, NotFoundError
from webhooks.domain.accounts import MANAGERS, TenantMember
from webhooks.domain.ports import UnitOfWork
from webhooks.domain.usage import UsageReport

MAX_RANGE_DAYS = 366


class UsageService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def report(
        self, who: TenantMember, since: date | None, until: date | None
    ) -> UsageReport:
        if who.role not in MANAGERS:
            raise ForbiddenError("Only owners and admins can read usage.")
        today = self._clock.now().astimezone(UTC).date()
        end = until if until is not None else today
        start = since if since is not None else end - timedelta(days=29)
        if start > end:
            raise BadRequestError("`since` must not be after `until`.")
        if (end - start).days > MAX_RANGE_DAYS:
            raise BadRequestError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            tenant = await repos.tenants.get(who.tenant_id)
            if tenant is None:
                raise NotFoundError("Tenant not found.")
            days = await repos.usage.daily_range(start, end)
        return UsageReport(
            plan=tenant.plan,
            monthly_message_limit=tenant.monthly_message_limit,
            application_limit=tenant.application_limit,
            endpoint_limit=tenant.endpoint_limit,
            days=days,
        )
