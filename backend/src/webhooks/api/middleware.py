"""Per-request rules every route shares (design C.8.1).

- Each request gets a new `req_` ID, returned in `X-Request-Id`; an incoming one is ignored
  so clients cannot inject values into logs (NFR-OBS-02).
- Every response says `Cache-Control: no-store`.
- A request that carries a body must be `application/json`, else 415.
"""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from webhooks.api.errors import error_response
from webhooks.core.ids import new_id

_BODY_METHODS = {"POST", "PUT", "PATCH"}


def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    return "transfer-encoding" in request.headers or (length is not None and length != "0")


async def _per_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request.state.request_id = new_id("req")
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if request.method in _BODY_METHODS and _has_body(request) and media_type != "application/json":
        return error_response(request, "unsupported_media_type", "Send application/json.")
    response = await call_next(request)
    response.headers["X-Request-Id"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    return response


def install(app: FastAPI) -> None:
    app.middleware("http")(_per_request)
