"""Per-request rules every route shares (design C.8.1).

- Each request gets a new `req_` ID, returned in `X-Request-Id`; an incoming one is ignored
  so clients cannot inject values into logs (NFR-OBS-02).
- Every response says `Cache-Control: no-store`.
- A request that carries a body must be `application/json`, else 415.
- Each request ends in one JSON log line: method, path (never the query string), status,
  duration and the request, tenant and message IDs once known (NFR-OBS-02, FR-OPS-07).
"""

import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from webhooks.api.errors import error_response
from webhooks.core.ids import new_id
from webhooks.core.logging import bind

log = logging.getLogger("webhooks.access")

_BODY_METHODS = {"POST", "PUT", "PATCH"}


def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    return "transfer-encoding" in request.headers or (length is not None and length != "0")


async def _per_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    request.state.request_id = new_id("req")
    bind(request_id=request.state.request_id, tenant_id=None, message_id=None)
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if request.method in _BODY_METHODS and _has_body(request) and media_type != "application/json":
        return error_response(request, "unsupported_media_type", "Send application/json.")
    response = await call_next(request)
    response.headers["X-Request-Id"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    log.info(
        "%s %s %s",
        request.method,
        request.url.path,
        response.status_code,
        extra={
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "tenant_id": getattr(request.state, "tenant_id", None),
            "message_id": getattr(request.state, "message_id", None)
            or request.path_params.get("message_id"),
        },
    )
    return response


def install(app: FastAPI) -> None:
    app.middleware("http")(_per_request)
