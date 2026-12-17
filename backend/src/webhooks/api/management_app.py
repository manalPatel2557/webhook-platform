"""Split management-only API ASGI app (NFR-SCAL-03): CRUD, portal, replay, logs, admin."""

from webhooks.api.main import create_app

app = create_app(role="management")
