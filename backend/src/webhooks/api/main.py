"""API process entry point (design C.1). Routes are added milestone by milestone (M3-M6)."""

from fastapi import FastAPI

from webhooks.api import errors, middleware


def create_app() -> FastAPI:
    app = FastAPI(title="Webhook Platform", version="1.0.0")
    errors.install(app)
    middleware.install(app)
    return app


app = create_app()
