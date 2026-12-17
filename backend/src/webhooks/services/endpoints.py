"""Endpoints of an application (routes 19-25, FR-END-01 to 03, 09, 10).

URL checks resolve DNS, so they run before the transaction opens: no transaction waits on
the network. The worker checks the URL again before every attempt (M4), which is what stops
a name that later rebinds to a private address.

Every endpoint is created with signing secret version 1 (FR-SEC-01). Sealing and opening it
happen outside the transaction, so no transaction waits on the key provider. Custom headers
(FR-END-08) are sealed the same way, as one JSON object; only their names are shown.
"""

import builtins
import json
import re
import secrets
from typing import Any

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    FieldError,
    NotFoundError,
    PlanLimitError,
    QuotaExceededError,
    UnknownEventTypeError,
)
from webhooks.core.ids import new_id
from webhooks.domain.accounts import Principal
from webhooks.domain.audit import AuditEvent
from webhooks.domain.endpoints import (
    ENDPOINT_KINDS,
    KIND_HTTP,
    KIND_KAFKA,
    MANUAL,
    MAX_IN_FLIGHT,
    Endpoint,
)
from webhooks.domain.ports import (
    After,
    KeyPairFactory,
    Repositories,
    SecretCipher,
    UnitOfWork,
    UrlGuard,
)
from webhooks.domain.secrets import (
    ROTATION_OVERLAP,
    SCHEMES,
    SECRET_BYTES,
    SealedSecret,
    SecretVersion,
    SigningVersion,
    context,
    destination_context,
    headers_context,
)
from webhooks.domain.transform import validate_template

CANCEL_REASON = "endpoint_disabled"  # FR-END-09
_BROKER = re.compile(r"[A-Za-z0-9.-]+:[0-9]{1,5}")


async def disable_and_cancel(repos: Repositories, endpoint_ids: list[str]) -> None:
    """Waiting jobs of disabled endpoints are cancelled; in-flight attempts finish (T9)."""
    if endpoint_ids:
        await repos.jobs.cancel_waiting(endpoint_ids, CANCEL_REASON)


class EndpointService:
    def __init__(
        self,
        uow: UnitOfWork,
        guard: UrlGuard,
        cipher: SecretCipher,
        clock: Clock,
        keypair: KeyPairFactory | None = None,
        mldsa65_keypair: KeyPairFactory | None = None,
        allow_kafka: bool = False,
    ) -> None:
        self._uow = uow
        # aiokafka resolves brokers itself and follows advertised brokers, so the SSRF pin
        # cannot hold: Kafka destinations are an operator opt-in for trusted tenants only.
        self._allow_kafka = allow_kafka
        self._guard = guard
        self._cipher = cipher
        self._clock = clock
        self._keypair = keypair
        self._mldsa65_keypair = mldsa65_keypair

    async def create(
        self,
        tenant_id: str,
        app_ref: str,
        url: str,
        description: str | None,
        filters: list[str],
        max_in_flight: int = MAX_IN_FLIGHT,
        rate_limit: int | None = None,
        headers: dict[str, str] | None = None,
        ordered: bool = False,
        transform: dict[str, Any] | None = None,
        kind: str = KIND_HTTP,
        destination_config: dict[str, Any] | None = None,
    ) -> Endpoint:
        if kind not in ENDPOINT_KINDS:
            raise FieldError(
                "Invalid endpoint kind.",
                [{"field": "kind", "code": "invalid_kind", "message": "Invalid endpoint kind."}],
            )
        _check_transform(transform)
        if kind == KIND_KAFKA:
            if not self._allow_kafka:
                raise FieldError(
                    "Kafka destinations are disabled on this server.",
                    [
                        {
                            "field": "kind",
                            "code": "kafka_disabled",
                            "message": "Kafka destinations are disabled on this server.",
                        }
                    ],
                )
            for broker in (destination_config or {}).get("brokers", []):
                if not _BROKER.fullmatch(str(broker)):
                    raise FieldError(
                        "Invalid Kafka broker.",
                        [
                            {
                                "field": "kafka.brokers",
                                "code": "invalid_broker",
                                "message": "Each broker must be host:port.",
                            }
                        ],
                    )
                host = str(broker).rsplit(":", 1)[0]
                await self._guard.check(f"https://{host}")  # SSRF check every broker (FR-DST-01)
        elif kind == KIND_HTTP or url.startswith("http"):
            await self._guard.check(url)
        now, endpoint_id = self._clock.now(), new_id("ep")
        sealed = await self._cipher.seal(
            secrets.token_bytes(SECRET_BYTES), context(tenant_id, endpoint_id, 1)
        )
        sealed_headers = await self._seal_headers(tenant_id, endpoint_id, headers)
        sealed_dest = (
            await self._cipher.seal(
                json.dumps(destination_config, sort_keys=True).encode(),
                destination_context(tenant_id, endpoint_id),
            )
            if destination_config is not None
            else None
        )
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app_id = await self._app_id(repos, app_ref)
            await self._known_types(repos, filters)
            tenant = await repos.tenants.get(tenant_id)
            if tenant is not None and tenant.endpoint_limit is not None:
                locked = await repos.tenants.lock_for_limit(tenant_id)
                limit = locked.endpoint_limit if locked else tenant.endpoint_limit
                if limit is not None and await repos.endpoints.count_tenant_active() >= limit:
                    raise PlanLimitError(f"Endpoint limit of {limit} reached for this plan.")
            count, quota = await repos.endpoints.count_locked(app_id)
            if count >= quota:  # FR-END-07
                raise QuotaExceededError(f"This application can have {quota} endpoints.")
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
                max_in_flight,
                rate_limit,
                sorted(headers or {}),
                ordered,
                transform,
                kind,
            )
            await repos.endpoints.add(endpoint, sealed_headers, sealed_dest)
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
        max_in_flight: int | None = None,
        rate_limit: int | None = None,
        set_rate_limit: bool = False,
        headers: dict[str, str] | None = None,
        set_headers: bool = False,
        ordered: bool | None = None,
        transform: dict[str, Any] | None = None,
        set_transform: bool = False,
    ) -> Endpoint:
        """`set_headers` replaces all custom headers with `headers` (None removes them)."""
        if set_transform and transform is not None:
            _check_transform(transform)
        if url is not None:
            await self._guard.check(url)  # a new URL is checked again (route 22)
        sealed_headers = (
            await self._seal_headers(tenant_id, endpoint_id, headers) if set_headers else None
        )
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
                max_in_flight=max_in_flight,
                rate_limit=rate_limit,
                set_rate_limit=set_rate_limit,
                headers=sealed_headers,
                header_names=sorted(headers or {}) if set_headers else None,
                ordered=ordered,
                transform=transform,
                set_transform=set_transform,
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

    async def rotate(
        self,
        who: Principal,
        app_ref: str,
        endpoint_id: str,
        scheme: str | None,
        request_id: str | None,
    ) -> tuple[SecretVersion, bytes]:
        """New version v+1; older versions stay valid for the overlap (FR-SEC-02, UC-09).

        `scheme` switches between v1 and v2a (FR-SEC-07); None keeps the newest version's.
        Returns the new version with its secret (v1) or public key (v2a), shown once.
        """
        if scheme is not None and scheme not in SCHEMES:
            raise ValueError("scheme must be v1, v2a, or mldsa65")
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            endpoint = await self._get(repos, app_ref, endpoint_id)
            current = await repos.secrets.active_versions(endpoint.id, self._clock.now())
            version = await repos.secrets.latest_version(endpoint.id) + 1
        scheme = scheme or (current[-1].scheme if current else "v1")
        if scheme == "v2a":
            if self._keypair is None:
                raise RuntimeError("v2a needs a key-pair factory")
            private, public = self._keypair()
            shown: bytes = public
        elif scheme == "mldsa65":
            if self._mldsa65_keypair is None:
                raise RuntimeError("mldsa65 needs a key-pair factory")
            private, public = self._mldsa65_keypair()
            shown = public
        else:
            private, public = secrets.token_bytes(SECRET_BYTES), None
            shown = private
        sealed = await self._cipher.seal(private, context(who.tenant_id, endpoint.id, version))
        now = self._clock.now()
        new = SecretVersion(version, scheme, sealed, now, None, public)
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            await self._get(repos, app_ref, endpoint_id)  # still there
            await repos.secrets.end_overlap(endpoint.id, now + ROTATION_OVERLAP)
            await repos.secrets.add_version(endpoint.id, new)  # ConflictError on a race
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "secret.rotated",
                    "endpoint",
                    endpoint.id,
                    request_id,
                )
            )
        return new, shown

    async def reveal(
        self, who: Principal, app_ref: str, endpoint_id: str, request_id: str | None
    ) -> builtins.list[tuple[SecretVersion, bytes]]:
        """Each active version with its secret (route 26). Audited, even if opening fails.

        A v2a version shows only its public key; the private key is never opened here."""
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
            (
                v,
                v.public_key
                if v.public_key is not None
                else await self._cipher.open(
                    v.sealed, context(who.tenant_id, endpoint.id, v.version)
                ),
            )
            for v in versions
        ]

    async def _seal_headers(
        self, tenant_id: str, endpoint_id: str, headers: dict[str, str] | None
    ) -> SealedSecret | None:
        if not headers:
            return None
        plaintext = json.dumps(headers, sort_keys=True).encode()
        return await self._cipher.seal(plaintext, headers_context(tenant_id, endpoint_id))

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


def _check_transform(transform: dict[str, Any] | None) -> None:
    if transform is None:
        return
    if err := validate_template(transform):
        raise FieldError(err, [{"field": "transform", "code": "invalid_transform", "message": err}])
