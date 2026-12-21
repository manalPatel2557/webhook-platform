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
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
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
    "idempotency_conflict": 409,
    "quota_exceeded": 409,
    "endpoint_disabled": 409,
    "payload_too_large": 413,
    "unsupported_media_type": 415,
    "unknown_event_type": 422,
    "url_not_allowed": 422,
    "https_required": 422,
    "validation_failed": 422,
    "rate_limited": 429,  # with Retry-After (FR-OPS-05)
    "plan_limit": 429,  # tenant plan limit reached (FR-BIL-02)
    "internal_error": 500,
    "unsealable": 500,  # a stored sealed value is damaged (P1-02)
    "unavailable": 503,
    "key_unavailable": 503,  # master key not loaded (FR-SEC-06)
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
        if isinstance(part, str) and part.startswith("kind:"):  # a union branch, not a field
            continue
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


def unavailable(request: Request) -> JSONResponse:
    """503 for a lost or overloaded database; middleware sheds load with the same answer."""
    return error_response(
        request, "unavailable", "The database is unavailable; nothing was stored."
    )


async def _database_down(request: Request, exc: Exception) -> JSONResponse:
    log.warning("database unavailable: %s", type(exc).__name__)  # no details: may hold a URL
    return unavailable(request)


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error")  # the traceback goes to the log, never to the client
    return error_response(request, "internal_error", "Internal error.")


def install(app: FastAPI) -> None:
    app.add_exception_handler(WebhookError, _webhook_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    # FR-ING-03: a lost database is a 503, never a 202; asyncpg refusals arrive as OSError,
    # and PoolTimeout means every connection stayed busy (overload)
    for lost in (OperationalError, InterfaceError, PoolTimeout, OSError):
        app.add_exception_handler(lost, _database_down)
    app.add_exception_handler(Exception, _unexpected_error)
