"""API process entry point and composition root (design C.1, C.3).

The adapters (database, password hasher, URL guard, key provider) are built at startup and
passed to the services; routes reach the services through `app.state`. Building them in the
lifespan, not at import, lets `app.openapi()` run without a database.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI

from webhooks.api import errors, middleware
from webhooks.api.pagination import Cursors
from webhooks.api.routes.v1 import (
    api_keys,
    applications,
    attempts,
    audit,
    auth,
    endpoints,
    event_types,
    health,
    inbound,
    members,
    messages,
    metrics,
    portal,
    replay_tasks,
    tenant,
    usage,
)
from webhooks.api.schemas.common import ErrorOut
from webhooks.core import config
from webhooks.core.clock import Clock, SystemClock
from webhooks.db.session import SqlUnitOfWork, pooled_engine
from webhooks.integrations.valkey import ValkeyRateLimiter
from webhooks.observability.tracing import tracer_from_env
from webhooks.security import key_provider
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.http_transport import EgressResolver
from webhooks.security.inbound import HmacInboundVerifier
from webhooks.security.mtls import client_ssl_from_env
from webhooks.security.passwords import Argon2PasswordHasher
from webhooks.security.signing import new_ed25519_key, new_mldsa65_key
from webhooks.security.ssrf import Resolver, SsrfGuard, system_resolver
from webhooks.security.webauthn import WebAuthnPasskeys
from webhooks.services.api_keys import ApiKeyService
from webhooks.services.applications import ApplicationService
from webhooks.services.audit import AuditService
from webhooks.services.auth import AuthService
from webhooks.services.endpoints import EndpointService
from webhooks.services.event_types import EventTypeService
from webhooks.services.health import HealthService
from webhooks.services.inbound import InboundService
from webhooks.services.ingestion import IngestionService
from webhooks.services.logs import LogService
from webhooks.services.members import MemberService
from webhooks.services.portal import PortalService
from webhooks.services.replay import ReplayService
from webhooks.services.tenants import TenantService
from webhooks.services.usage import UsageService

# ten requests per pooled connection (pooled_engine keeps 10): about a second's work for one process
DEFAULT_MAX_IN_FLIGHT = 100


def _cursor_key() -> bytes:
    key = os.environ["WEBHOOK_CURSOR_KEY"]
    if len(key) < 32:
        raise RuntimeError("WEBHOOK_CURSOR_KEY must be at least 32 characters (C.8.4).")
    return key.encode()


def create_app(
    clock: Clock | None = None,
    resolve: Resolver = system_resolver,
    role: Literal["all", "ingestion", "management"] = "all",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        config.check(["WEBHOOK_APP_DATABASE_URL", "WEBHOOK_CURSOR_KEY", *config.key_settings()])
        internal_ssl = client_ssl_from_env()
        connect_args: dict[str, object] = {} if internal_ssl is None else {"ssl": internal_ssl}
        engine = pooled_engine(os.environ["WEBHOOK_APP_DATABASE_URL"], connect_args)
        uow, now = SqlUnitOfWork(engine), clock or SystemClock()
        public_url = os.environ.get("WEBHOOK_PUBLIC_URL")  # passkeys need it (FR-AUTH-02)
        passkeys = WebAuthnPasskeys(public_url) if public_url else None
        app.state.auth = AuthService(uow, Argon2PasswordHasher(), now, passkeys)
        app.state.tenants = TenantService(uow)
        app.state.api_keys = ApiKeyService(uow, now)
        app.state.applications = ApplicationService(uow, now)
        app.state.event_types = EventTypeService(uow, now)
        dev_mode = os.environ.get("WEBHOOK_DEV_MODE", "false") == "true"  # FR-END-10
        egress_url = os.environ.get("WEBHOOK_EGRESS_PROXY_URL")  # set where DNS is out of reach
        names = EgressResolver(egress_url, internal_ssl) if egress_url else resolve
        guard = SsrfGuard(allow_http=dev_mode, resolve=names)
        # fails closed: no key file, no start (NFR-SEC-06)
        cipher = EnvelopeCipher(key_provider.from_env())
        tracer = tracer_from_env("webhook-api")
        app.state.tracer = tracer
        app.state.endpoints = EndpointService(
            uow,
            guard,
            cipher,
            now,
            new_ed25519_key,
            new_mldsa65_key,
            allow_kafka=os.environ.get("WEBHOOK_KAFKA_DESTINATIONS", "false") == "true",
        )
        write_outbox = os.environ.get("WEBHOOK_QUEUE_BACKEND", "postgres") == "kafka"
        app.state.ingestion = IngestionService(uow, now, cipher, tracer, write_outbox=write_outbox)
        app.state.inbound = InboundService(
            uow, cipher, HmacInboundVerifier(), app.state.ingestion, now
        )
        app.state.logs = LogService(uow, cipher)
        app.state.replays = ReplayService(uow, now, cipher)
        app.state.members = MemberService(uow, now)
        app.state.audit = AuditService(uow)
        app.state.portal = PortalService(uow, now)
        app.state.usage = UsageService(uow, now)
        valkey_url = os.environ.get("WEBHOOK_VALKEY_URL")  # FR-OPS-05; unset: no rate limits
        app.state.limiter = ValkeyRateLimiter(valkey_url) if valkey_url else None
        if role != "management":  # per process; the middleware takes one slot per request
            slots = int(os.environ.get("WEBHOOK_MAX_IN_FLIGHT_REQUESTS") or DEFAULT_MAX_IN_FLIGHT)
            app.state.request_slots = asyncio.Semaphore(slots)
        app.state.health = HealthService(uow)  # the API needs PostgreSQL only (FR-OPS-03)
        app.state.clock = now
        app.state.cursors = Cursors(_cursor_key(), now)
        yield
        if hasattr(tracer, "shutdown"):
            tracer.shutdown()
        if app.state.limiter is not None:
            await app.state.limiter.close()
        await engine.dispose()

    errors_doc = {"model": ErrorOut, "description": "Error (C.8.3)"}
    app = FastAPI(
        title="Webhook Platform",
        version="1.1.0",
        lifespan=lifespan,
        # replaces FastAPI's default 422 body, which this API never sends
        responses={"4XX": errors_doc, "5XX": errors_doc},
    )
    errors.install(app)
    middleware.install(app)
    app.include_router(health.router)
    app.include_router(metrics.router)
    if role in ("all", "ingestion"):
        app.include_router(messages.ingest_router)
        app.include_router(inbound.ingest_router)
    if role in ("all", "management"):
        app.include_router(auth.router)
        app.include_router(tenant.router)
        app.include_router(api_keys.router)
        app.include_router(applications.router)
        app.include_router(event_types.router)
        app.include_router(endpoints.router)
        app.include_router(messages.router)
        app.include_router(attempts.router)
        app.include_router(members.router)
        app.include_router(audit.router)
        app.include_router(replay_tasks.router)
        app.include_router(portal.router)
        app.include_router(usage.router)
        app.include_router(inbound.router)
    return app


app = create_app()
