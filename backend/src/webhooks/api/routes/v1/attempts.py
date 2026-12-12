"""Routes 30-31 (design C.8.6): the attempts of one message, and of one endpoint (FR-LOG-02)."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.messages import AttemptOut, AttemptPage
from webhooks.domain.accounts import Principal
from webhooks.domain.logs import Attempt, AttemptStatus
from webhooks.services.logs import LogService

router = APIRouter(prefix="/v1/apps/{app}", tags=["attempts"])

Reader = Annotated[Principal, Depends(authorize("messages:read"))]
Pages = Annotated[Cursors, Depends(cursors)]


def _logs(request: Request) -> LogService:
    service: LogService = request.app.state.logs
    return service


Logs = Annotated[LogService, Depends(_logs)]


def _page(pages: Cursors, found: list[Attempt], limit: int, listing: str) -> AttemptPage:
    shown, next_cursor = pages.page(found, limit, listing, lambda a: (a.started_at, a.id))
    return AttemptPage(
        data=[AttemptOut.model_validate(asdict(a)) for a in shown], next_cursor=next_cursor
    )


@router.get("/messages/{message_id}/attempts")
async def list_message_attempts(
    app: str,
    message_id: str,
    who: Reader,
    logs: Logs,
    pages: Pages,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> AttemptPage:
    """Newest first, across every endpoint the message went to."""
    listing = f"attempts:{app}:{message_id}:started_at_desc"
    after = pages.decode(cursor, listing)
    found = await logs.message_attempts(who.tenant_id, app, message_id, limit + 1, after)
    return _page(pages, found, limit, listing)


@router.get("/endpoints/{endpoint_id}/attempts")
async def list_endpoint_attempts(
    app: str,
    endpoint_id: str,
    who: Reader,
    logs: Logs,
    pages: Pages,
    status: AttemptStatus | None = None,
    since: AwareDatetime | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> AttemptPage:
    """Newest first. `status=succeeded` is a 2xx, `failed` any recorded error; an attempt
    still running matches neither."""
    listing = f"attempts:{app}:{endpoint_id}:{status}:{since}:started_at_desc"
    after = pages.decode(cursor, listing)
    found = await logs.endpoint_attempts(
        who.tenant_id, app, endpoint_id, status, since, limit + 1, after
    )
    return _page(pages, found, limit, listing)
