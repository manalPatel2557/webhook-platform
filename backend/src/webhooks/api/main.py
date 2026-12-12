"""API process entry point and composition root (design C.1, C.3).

The adapters (database, password hasher, URL guard, key provider) are built at startup and
passed to the services; routes reach the services through `app.state`. Building them in the
lifespan, not at import, lets `app.openapi()` run without a database.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.api import errors, middleware
from webhooks.api.pagination import Cursors
from webhooks.api.routes.v1 import (
    api_keys,
    applications,
    attempts,
    auth,
    endpoints,
    event_types,
    health,
    messages,
    tenant,
)
from webhooks.api.schemas.common import ErrorOut
from webhooks.core.clock import Clock, SystemClock
from webhooks.db.session import SqlUnitOfWork
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.passwords import Argon2PasswordHasher
from webhooks.security.ssrf import Resolver, SsrfGuard, system_resolver
from webhooks.services.api_keys import ApiKeyService
from webhooks.services.applications import ApplicationService
from webhooks.services.auth import AuthService
from webhooks.services.endpoints import EndpointService
from webhooks.services.event_types import EventTypeService
from webhooks.services.health import HealthService
from webhooks.services.ingestion import IngestionService
from webhooks.services.logs import LogService
from webhooks.services.replay import ReplayService
from webhooks.services.tenants import TenantService


def _cursor_key() -> bytes:
    key = os.environ["WEBHOOK_CURSOR_KEY"]
    if len(key) < 32:
        raise RuntimeError("WEBHOOK_CURSOR_KEY must be at least 32 characters (C.8.4).")
    return key.encode()


def create_app(clock: Clock | None = None, resolve: Resolver = system_resolver) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(os.environ["WEBHOOK_APP_DATABASE_URL"])
        uow, now = SqlUnitOfWork(engine), clock or SystemClock()
        app.state.auth = AuthService(uow, Argon2PasswordHasher(), now)
        app.state.tenants = TenantService(uow)
        app.state.api_keys = ApiKeyService(uow, now)
        app.state.applications = ApplicationService(uow, now)
        app.state.event_types = EventTypeService(uow, now)
        dev_mode = os.environ.get("WEBHOOK_DEV_MODE", "false") == "true"  # FR-END-10
        guard = SsrfGuard(allow_http=dev_mode, resolve=resolve)
        # fails closed: no key file, no start (NFR-SEC-06)
        cipher = EnvelopeCipher(LocalKeyProvider.from_file(os.environ["WEBHOOK_MASTER_KEY_FILE"]))
        app.state.endpoints = EndpointService(uow, guard, cipher, now)
        app.state.ingestion = IngestionService(uow, now)
        app.state.logs = LogService(uow)
        app.state.replays = ReplayService(uow)
        app.state.health = HealthService(uow)  # the API needs PostgreSQL only (FR-OPS-03)
        app.state.cursors = Cursors(_cursor_key(), now)
        yield
        await engine.dispose()

    errors_doc = {"model": ErrorOut, "description": "Error (C.8.3)"}
    app = FastAPI(
        title="Webhook Platform",
        version="1.0.0",
        lifespan=lifespan,
        # replaces FastAPI's default 422 body, which this API never sends
        responses={"4XX": errors_doc, "5XX": errors_doc},
    )
    errors.install(app)
    middleware.install(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(tenant.router)
    app.include_router(api_keys.router)
    app.include_router(applications.router)
    app.include_router(event_types.router)
    app.include_router(endpoints.router)
    app.include_router(messages.router)
    app.include_router(attempts.router)
    return app


app = create_app()
