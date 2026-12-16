"""Bulk replay (FR-LOG-04): the reserved V1.1 routes of C.8.6."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import authorize, request_id
from webhooks.api.schemas.v11 import EndpointReplay, ReplayTaskOut
from webhooks.domain.accounts import Principal
from webhooks.services.replay import ReplayService

router = APIRouter(tags=["replay"])

Replayer = Annotated[Principal, Depends(authorize("replay:write"))]
Reader = Annotated[Principal, Depends(authorize("messages:read"))]
RequestId = Annotated[str | None, Depends(request_id)]


def _service(request: Request) -> ReplayService:
    service: ReplayService = request.app.state.replays
    return service


Service = Annotated[ReplayService, Depends(_service)]


@router.post("/v1/apps/{app}/endpoints/{endpoint_id}/replay", status_code=202)
async def replay_endpoint(
    app: str,
    endpoint_id: str,
    body: EndpointReplay,
    response: Response,
    who: Replayer,
    service: Service,
    rid: RequestId,
) -> ReplayTaskOut:
    """Replay the endpoint's dead or cancelled messages since a time, in the background."""
    task = await service.replay_endpoint(who, app, endpoint_id, body.since, body.statuses, rid)
    response.headers["Location"] = f"/v1/replay-tasks/{task.id}"
    return ReplayTaskOut.model_validate(asdict(task))


@router.get("/v1/replay-tasks/{task_id}")
async def get_replay_task(task_id: str, who: Reader, service: Service) -> ReplayTaskOut:
    return ReplayTaskOut.model_validate(asdict(await service.task(who, task_id)))
