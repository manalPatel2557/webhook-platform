"""Endpoints of an application (routes 19-25, FR-END-01 to 03, 09, 10).

URL checks resolve DNS, so they run before the transaction opens: no transaction waits on
the network. The worker checks the URL again before every attempt (M4), which is what stops
a name that later rebinds to a private address.

Every endpoint is created with signing secret version 1 (FR-SEC-01). Sealing and opening it
happen outside the transaction, so no transaction waits on the key provider.
"""

import builtins
import secrets

from webhooks.core.clock import Clock
from webhooks.core.errors import NotFoundError, QuotaExceededError, UnknownEventTypeError
from webhooks.core.ids import new_id
from webhooks.domain.accounts import Principal
from webhooks.domain.audit import AuditEvent
from webhooks.domain.endpoints import ENDPOINT_QUOTA, MANUAL, Endpoint
from webhooks.domain.ports import After, Repositories, SecretCipher, UnitOfWork, UrlGuard
from webhooks.domain.secrets import SECRET_BYTES, SecretVersion, SigningVersion, context

CANCEL_REASON = "endpoint_disabled"  # FR-END-09


async def disable_and_cancel(repos: Repositories, endpoint_ids: list[str]) -> None:
    """Waiting jobs of disabled endpoints are cancelled; in-flight attempts finish (T9)."""
    if endpoint_ids:
        await repos.jobs.cancel_waiting(endpoint_ids, CANCEL_REASON)


class EndpointService:
    def __init__(
        self, uow: UnitOfWork, guard: UrlGuard, cipher: SecretCipher, clock: Clock
    ) -> None:
        self._uow = uow
        self._guard = guard
        self._cipher = cipher
        self._clock = clock

    async def create(
        self, tenant_id: str, app_ref: str, url: str, description: str | None, filters: list[str]
    ) -> Endpoint:
        await self._guard.check(url)
        now, endpoint_id = self._clock.now(), new_id("ep")
        sealed = await self._cipher.seal(
            secrets.token_bytes(SECRET_BYTES), context(tenant_id, endpoint_id, 1)
        )
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app_id = await self._app_id(repos, app_ref)
            await self._known_types(repos, filters)
            if await repos.endpoints.count_locked(app_id) >= ENDPOINT_QUOTA:
                raise QuotaExceededError(f"An application can have {ENDPOINT_QUOTA} endpoints.")
            endpoint = Endpoint(
                endpoint_id,
                app_id,
                url,
                description,
                filters,
                True,
                None,
                None,
                None,
                None,
                now,
                now,
                [SigningVersion(1, "v1", None)],
            )
            await repos.endpoints.add(endpoint)
            await repos.secrets.add_version(endpoint_id, SecretVersion(1, "v1", sealed, now, None))
        return endpoint

    async def get(self, tenant_id: str, app_ref: str, endpoint_id: str) -> Endpoint:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await self._get(repos, app_ref, endpoint_id)

    async def list(self, tenant_id: str, app_ref: str, limit: int, after: After) -> list[Endpoint]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.endpoints.list(await self._app_id(repos, app_ref), limit, after)

    async def update(
        self,
        tenant_id: str,
        app_ref: str,
        endpoint_id: str,
        *,
        url: str | None,
        description: str | None,
        set_description: bool,
        filters: builtins.list[str] | None,
    ) -> Endpoint:
        if url is not None:
            await self._guard.check(url)  # a new URL is checked again (route 22)
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            if filters is not None:
                await self._known_types(repos, filters)
            await repos.endpoints.update(
                endpoint.id,
                url=url,
                description=description,
                set_description=set_description,
                filters=filters,
            )
            return await self._get(repos, app_ref, endpoint_id)

    async def disable(self, tenant_id: str, app_ref: str, endpoint_id: str) -> Endpoint:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            await repos.endpoints.disable(endpoint.id, MANUAL)
            await disable_and_cancel(repos, [endpoint.id])
            return await self._get(repos, app_ref, endpoint_id)

    async def enable(self, tenant_id: str, app_ref: str, endpoint_id: str) -> Endpoint:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            await repos.endpoints.enable(endpoint.id)
            return await self._get(repos, app_ref, endpoint_id)

    async def delete(self, tenant_id: str, app_ref: str, endpoint_id: str) -> None:
        # shortcut: secret rows are destroyed by maintenance once no job is in flight (M6)
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            await repos.endpoints.delete(endpoint.id)
            await disable_and_cancel(repos, [endpoint.id])

    async def reveal(
        self, who: Principal, app_ref: str, endpoint_id: str, request_id: str | None
    ) -> builtins.list[tuple[SecretVersion, bytes]]:
        """Each active version with its secret (route 26). Audited, even if opening fails."""
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            versions = await repos.secrets.active_versions(endpoint.id, self._clock.now())
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "secret.revealed",
                    "endpoint",
                    endpoint.id,
                    request_id,
                )
            )
        return [
            (v, await self._cipher.open(v.sealed, context(who.tenant_id, endpoint.id, v.version)))
            for v in versions
        ]

    @staticmethod
    async def _app_id(repos: Repositories, app_ref: str) -> str:
        app = await repos.applications.get(app_ref)
        if app is None:
            raise NotFoundError("Application not found.")
        return app.id

    async def _get(self, repos: Repositories, app_ref: str, endpoint_id: str) -> Endpoint:
        endpoint = await repos.endpoints.get(await self._app_id(repos, app_ref), endpoint_id)
        if endpoint is None:
            raise NotFoundError("Endpoint not found.")
        return endpoint

    @staticmethod
    async def _known_types(repos: Repositories, filters: builtins.list[str]) -> None:
        """Exact filters must name registered, unarchived types (DB-02); prefixes need not."""
        exact = [f for f in filters if f != "*" and not f.endswith(".*")]
        unknown = set(await repos.event_types.unknown(exact)) if exact else set()
        if unknown:
            raise UnknownEventTypeError(
                "Some filters name event types that are not registered.",
                [
                    {
                        "field": f"filters[{i}]",
                        "code": "unknown_event_type",
                        "message": f"{f} is not a registered event type.",
                    }
                    for i, f in enumerate(filters)
                    if f in unknown
                ],
            )
