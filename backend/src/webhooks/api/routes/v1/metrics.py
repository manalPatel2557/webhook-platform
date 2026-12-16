"""GET /metrics (FR-OPS-04): for Prometheus on the internal network. Caddy never forwards it
(infra/caddy/Caddyfile), so it is not reachable from outside."""

from fastapi import APIRouter, Response

from webhooks.observability.metrics import api_metrics

router = APIRouter(include_in_schema=False)


@router.get("/metrics")
async def metrics() -> Response:
    body, content_type = api_metrics()
    return Response(body, media_type=content_type)
