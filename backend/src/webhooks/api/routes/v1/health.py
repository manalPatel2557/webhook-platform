"""Route 33 (FR-OPS-03): liveness and readiness of the API process. No authentication."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from webhooks.services.health import HealthService

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", responses={503: {"description": "A dependency is down"}})
async def readyz(request: Request) -> JSONResponse:
    service: HealthService = request.app.state.health
    failing = await service.failing()
    if failing:
        return JSONResponse({"status": "unavailable", "failing": failing}, status_code=503)
    return JSONResponse({"status": "ok", "failing": []})
