"""Route 27 (design C.8.6): send a message to an application's endpoints."""

import json
from dataclasses import asdict
from decimal import Decimal
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from webhooks.api.dependencies import authorize
from webhooks.api.schemas.messages import MessageAccepted, MessageCreate
from webhooks.core.errors import BadRequestError, PayloadTooLargeError
from webhooks.domain.accounts import Principal
from webhooks.domain.messages import MAX_REQUEST_BYTES
from webhooks.services.ingestion import IngestionService

router = APIRouter(prefix="/v1/apps/{app}/messages", tags=["messages"])

Writer = Annotated[Principal, Depends(authorize("messages:write"))]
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


def _no_constants(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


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
        parsed = json.loads(raw, parse_float=Decimal, parse_constant=_no_constants)
    except ValueError:
        raise BadRequestError("Request body is not valid JSON.") from None
    try:
        body = MessageCreate.model_validate(parsed)
    except ValidationError as e:
        raise RequestValidationError(e.errors()) from None
    accepted, replayed = await service.send(
        who.tenant_id, app, body.event_type, body.data, idempotency_key
    )
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return MessageAccepted.model_validate(asdict(accepted))
