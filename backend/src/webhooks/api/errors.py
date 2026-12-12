"""The one error shape for every failure (FR-API-01, design C.8.3).

    {"error": {"code": ..., "message": ..., "request_id": ..., "details": [...]}}

Every handler builds its response with `error_response`, which also adds the request ID and
`Cache-Control: no-store`: unhandled errors are answered outside the middleware stack, so
the middleware alone cannot add them. A 500 never includes a stack trace.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from webhooks.core.errors import WebhookError

log = logging.getLogger(__name__)

# C.8.3 status for each code; codes join this table as the routes that raise them are built
STATUS = {
    "bad_request": 400,
    "invalid_cursor": 400,
    "cursor_mismatch": 400,
    "unauthenticated": 401,
    "invalid_credentials": 401,
    "forbidden": 403,
    "not_a_member": 403,
    "not_found": 404,
    "method_not_allowed": 405,
    "conflict": 409,
    "quota_exceeded": 409,
    "unsupported_media_type": 415,
    "unknown_event_type": 422,
    "url_not_allowed": 422,
    "https_required": 422,
    "validation_failed": 422,
    "internal_error": 500,
}
_HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}
_LOCATIONS = ("body", "query", "path", "header")


def error_response(
    request: Request,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    body: dict[str, object] = {"code": code, "message": message, "request_id": request_id}
    if details:
        body["details"] = details
    headers = {"Cache-Control": "no-store"}
    if request_id:
        headers["X-Request-Id"] = request_id
    return JSONResponse({"error": body}, status_code=STATUS[code], headers=headers)


def field_name(loc: tuple[int | str, ...]) -> str:
    """("body", "filters", 1) -> "filters[1]", the field style C.8.3 uses."""
    parts = loc[1:] if loc and loc[0] in _LOCATIONS and len(loc) > 1 else loc
    name = ""
    for part in parts:
        name += f"[{part}]" if isinstance(part, int) else (f".{part}" if name else str(part))
    return name


async def _webhook_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, WebhookError)
    return error_response(request, exc.code, str(exc) or exc.code, exc.details)


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    response = error_response(request, _HTTP_CODES.get(exc.status_code, "bad_request"), exc.detail)
    response.headers.update(exc.headers or {})  # keeps Allow on a 405 (RFC 9110)
    return response


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = exc.errors()
    if any(e["type"] == "json_invalid" for e in errors):
        return error_response(request, "bad_request", "Request body is not valid JSON.")
    details = [
        {"field": field_name(e["loc"]), "code": e["type"], "message": e["msg"]} for e in errors
    ]
    return error_response(request, "validation_failed", "Request is invalid.", details)


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error")  # the traceback goes to the log, never to the client
    return error_response(request, "internal_error", "Internal error.")


def install(app: FastAPI) -> None:
    app.add_exception_handler(WebhookError, _webhook_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unexpected_error)
