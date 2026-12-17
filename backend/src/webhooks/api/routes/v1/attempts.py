"""Routes 30-31 (design C.8.6): the attempts of one message, and of one endpoint (FR-LOG-02);
and a live stream of an endpoint's attempts (FR-LOG-05, Server-Sent Events)."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

from webhooks.api.dependencies import authorize, cursors
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.messages import AttemptOut, AttemptPage
from webhooks.core.clock import Clock, SystemClock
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


POLL = 2.0  # seconds between reads; each read is its own short transaction (FR-DEL-14)
STREAM_FOR = 300.0  # seconds; then the browser's EventSource reconnects on its own


def _clock(request: Request) -> Clock:
    clock: Clock = getattr(request.app.state, "clock", None) or SystemClock()
    return clock


ClockDep = Annotated[Clock, Depends(_clock)]


@router.get(
    "/endpoints/{endpoint_id}/attempts/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_endpoint_attempts(
    app: str, endpoint_id: str, request: Request, who: Reader, logs: Logs, clock: ClockDep
) -> StreamingResponse:
    """Each new or changed attempt of the last 10 minutes as an SSE `data:` line, oldest
    first; a comment line every poll keeps proxies from closing the connection."""
    since = clock.now() - timedelta(minutes=10)
    await logs.endpoint_attempts(who.tenant_id, app, endpoint_id, None, since, 1, None)  # 404s

    async def events() -> AsyncIterator[str]:
        seen: dict[str, datetime | None] = {}
        loop = asyncio.get_running_loop()
        stop_at = loop.time() + STREAM_FOR
        while loop.time() < stop_at and not await request.is_disconnected():
            found = await logs.endpoint_attempts(
                who.tenant_id, app, endpoint_id, None, since, 50, None
            )
            for attempt in reversed(found):
                if attempt.id not in seen or seen[attempt.id] != attempt.finished_at:
                    seen[attempt.id] = attempt.finished_at
                    shown = AttemptOut.model_validate(asdict(attempt)).model_dump_json()
                    yield f"data: {shown}\n\n"
            seen = {a.id: a.finished_at for a in found}  # bounded to the last read
            yield ": keep-alive\n\n"
            await asyncio.sleep(POLL)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )
