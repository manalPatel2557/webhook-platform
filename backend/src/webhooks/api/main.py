"""API process entry point and composition root (design C.1, C.3).

The adapters (database, password hasher) are built at startup and passed to the services;
routes reach the services through `app.state`. Building them in the lifespan, not at import,
lets `app.openapi()` run without a database.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.api import errors, middleware
from webhooks.api.routes.v1 import auth
from webhooks.core.clock import Clock, SystemClock
from webhooks.db.session import SqlUnitOfWork
from webhooks.security.passwords import Argon2PasswordHasher
from webhooks.services.auth import AuthService


def create_app(clock: Clock | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(os.environ["WEBHOOK_APP_DATABASE_URL"])
        app.state.auth = AuthService(
            SqlUnitOfWork(engine), Argon2PasswordHasher(), clock or SystemClock()
        )
        yield
        await engine.dispose()

    app = FastAPI(title="Webhook Platform", version="1.0.0", lifespan=lifespan)
    errors.install(app)
    middleware.install(app)
    app.include_router(auth.router)
    return app


app = create_app()
