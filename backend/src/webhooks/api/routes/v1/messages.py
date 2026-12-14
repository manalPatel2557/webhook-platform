"""Routes 27-29 and 32 (design C.8.6): send, list, show and replay messages."""

import json
from dataclasses import asdict
from decimal import Decimal
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime, ValidationError

from webhooks.api.dependencies import authorize, cursors, request_id
from webhooks.api.pagination import Cursor, Cursors, Limit
from webhooks.api.schemas.messages import (
    DeliveryOut,
    MessageAccepted,
    MessageCreate,
    MessageDetailOut,
    MessageHead,
    MessageOut,
    MessagePage,
    ReplayAccepted,
    ReplayedJob,
    ReplayRequest,
)
from webhooks.core.errors import BadRequestError, PayloadTooLargeError
from webhooks.domain.accounts import Principal
from webhooks.domain.event_types import NAME
from webhooks.domain.logs import MessageFilter, MessageStatus
from webhooks.domain.messages import MAX_REQUEST_BYTES
from webhooks.services.ingestion import IngestionService
from webhooks.services.logs import LogService
from webhooks.services.replay import ReplayService

router = APIRouter(prefix="/v1/apps/{app}/messages", tags=["messages"])

Writer = Annotated[Principal, Depends(authorize("messages:write"))]
Reader = Annotated[Principal, Depends(authorize("messages:read"))]
Pages = Annotated[Cursors, Depends(cursors)]
Replayer = Annotated[Principal, Depends(authorize("replay:write"))]
RequestId = Annotated[str | None, Depends(request_id)]
IdempotencyKey = Annotated[
    str | None,
    Header(
        pattern=r"^[\x20-\x7e]{1,255}$",
        description="1-255 printable ASCII characters; a retry with the same key gets the "
        "first answer back, for 24 hours (C.8.5)",
    ),
]


def _service(request: Request) -> IngestionService:
    service: IngestionService = request.app.state.ingestion
    return service


Service = Annotated[IngestionService, Depends(_service)]


def _logs(request: Request) -> LogService:
    service: LogService = request.app.state.logs
    return service


Logs = Annotated[LogService, Depends(_logs)]


def _replays(request: Request) -> ReplayService:
    service: ReplayService = request.app.state.replays
    return service


Replays = Annotated[ReplayService, Depends(_replays)]


def _no_constants(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("duplicate key")
    return found


MAX_DEPTH = 64  # C.8.1, T20


def _too_deep(value: object, depth: int = 1) -> bool:
    if depth > MAX_DEPTH:
        return True
    children = (
        value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    )
    return any(_too_deep(child, depth + 1) for child in children)


# The body is parsed here, not by FastAPI, so decimals keep their digits (DB-07); the
# contract still documents it.
_BODY = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": MessageCreate.model_json_schema()}},
    }
}


@router.post("", status_code=202, openapi_extra=_BODY)
async def send_message(
    app: str,
    request: Request,
    response: Response,
    who: Writer,
    service: Service,
    idempotency_key: IdempotencyKey = None,
) -> MessageAccepted:
    raw = await request.body()
    # shortcut: the whole body is read before this check; the proxy caps it first (M7)
    if len(raw) > MAX_REQUEST_BYTES:
        raise PayloadTooLargeError(f"The request is above {MAX_REQUEST_BYTES} bytes.")
    try:
        parsed = json.loads(
            raw,
            parse_float=Decimal,
            parse_constant=_no_constants,
            object_pairs_hook=_no_duplicates,
        )
    except (ValueError, RecursionError):  # RecursionError: nesting deep enough to break json
        raise BadRequestError("Request body is not valid JSON.") from None
    if _too_deep(parsed):
        raise BadRequestError(f"Request body is nested deeper than {MAX_DEPTH} levels.")
    try:
        body = MessageCreate.model_validate(parsed)
    except ValidationError as e:
        raise RequestValidationError(e.errors()) from None
    accepted, replayed = await service.send(
        who.tenant_id, app, body.event_type, body.data, idempotency_key
    )
    request.state.message_id = accepted.id  # for the request's log line (NFR-OBS-02)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return MessageAccepted.model_validate(asdict(accepted))


@router.get("")
async def list_messages(
    app: str,
    who: Reader,
    logs: Logs,
    pages: Pages,
    event_type: Annotated[str | None, Query(max_length=100, pattern=f"^{NAME.pattern}$")] = None,
    status: MessageStatus | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> MessagePage:
    """Newest first; sizes, never bodies (FR-LOG-01, FR-LOG-06). `since` is inclusive,
    `until` exclusive."""
    where = MessageFilter(event_type, status, since, until)
    listing = f"messages:{app}:{where}:created_at_desc"  # a cursor works only for these filters
    found = await logs.messages(who.tenant_id, app, where, limit + 1, pages.decode(cursor, listing))
    shown, next_cursor = pages.page(found, limit, listing, lambda m: (m.created_at, m.id))
    return MessagePage(
        data=[MessageOut.model_validate(asdict(m)) for m in shown], next_cursor=next_cursor
    )


@router.get("/{message_id}", response_model=MessageDetailOut)
async def get_message(app: str, message_id: str, who: Reader, logs: Logs) -> Response:
    """The envelope and one delivery row per job, replays included (FR-LOG-01)."""
    found = await logs.message(who.tenant_id, app, message_id)
    head = MessageHead(
        **asdict(found.summary),
        deliveries=[DeliveryOut.model_validate(asdict(d)) for d in found.deliveries],
    ).model_dump_json()
    # the stored bytes go in as they are: parsing them again could change a number (DB-07)
    content = head[:-1].encode() + b',"body":' + found.body + b"}"
    return Response(content, media_type="application/json")


@router.post("/{message_id}/replay", status_code=202)
async def replay_message(
    app: str,
    message_id: str,
    who: Replayer,
    replays: Replays,
    rid: RequestId,
    body: ReplayRequest | None = None,
) -> ReplayAccepted:
    """New jobs for the message, never a changed message (FR-LOG-03, DR-07). Without a body,
    every endpoint that originally got it and is still enabled; audited."""
    endpoint_id = body.endpoint_id if body else None
    created = await replays.replay(who, app, message_id, endpoint_id, rid)
    return ReplayAccepted(data=[ReplayedJob(endpoint_id=e, job_id=j) for e, j in created])
