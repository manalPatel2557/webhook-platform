"""Create, read, update, archive and list applications (routes 10-14, FR-APP-01)."""

from webhooks.core.clock import Clock
from webhooks.core.errors import NotFoundError, PlanLimitError
from webhooks.core.ids import new_id
from webhooks.domain.applications import Application
from webhooks.domain.endpoints import APPLICATION_ARCHIVED
from webhooks.domain.ports import After, ApplicationRepository, UnitOfWork
from webhooks.services.endpoints import disable_and_cancel


class ApplicationService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def create(self, tenant_id: str, name: str, external_id: str | None) -> Application:
        now = self._clock.now()
        app = Application(new_id("app"), name, external_id, now, now)
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            tenant = await repos.tenants.get(tenant_id)
            if tenant is not None and tenant.application_limit is not None:
                locked = await repos.tenants.lock_for_limit(tenant_id)
                limit = locked.application_limit if locked else tenant.application_limit
                if limit is not None and await repos.applications.count_active() >= limit:
                    raise PlanLimitError(f"Application limit of {limit} reached for this plan.")
            await repos.applications.add(app)  # ConflictError if the external ID is taken
        return app

    async def get(self, tenant_id: str, ref: str) -> Application:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await self._get(repos.applications, ref)

    async def list(self, tenant_id: str, limit: int, after: After) -> list[Application]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.applications.list(limit, after)

    async def update(
        self,
        tenant_id: str,
        ref: str,
        *,
        name: str | None,
        external_id: str | None,
        set_external_id: bool,
    ) -> Application:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app = await self._get(repos.applications, ref)
            await repos.applications.update(
                app.id, name=name, external_id=external_id, set_external_id=set_external_id
            )
            return await self._get(repos.applications, app.id)

    async def archive(self, tenant_id: str, ref: str) -> None:
        """Its endpoints are disabled and their waiting jobs cancelled (C.8.6 Deleting, T9)."""
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app = await self._get(repos.applications, ref)
            await repos.applications.archive(app.id)
            disabled = await repos.endpoints.disable_all(app.id, APPLICATION_ARCHIVED)
            await disable_and_cancel(repos, disabled)

    @staticmethod
    async def _get(applications: ApplicationRepository, ref: str) -> Application:
        app = await applications.get(ref)
        if app is None:  # missing, archived, or another tenant's: all look the same
            raise NotFoundError("Application not found.")
        return app
