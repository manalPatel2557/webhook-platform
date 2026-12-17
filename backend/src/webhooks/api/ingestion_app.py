"""Split ingestion-only API ASGI app (NFR-SCAL-03): serves POST /messages and /v1/in/* only."""

from webhooks.api.main import create_app

app = create_app(role="ingestion")
