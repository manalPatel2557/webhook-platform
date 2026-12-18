"""Per-request rules every route shares (design C.8.1).

- Each request gets a new `req_` ID, returned in `X-Request-Id`; an incoming one is ignored
  so clients cannot inject values into logs (NFR-OBS-02).
- Every response says `Cache-Control: no-store`.
- A request that carries a body must be `application/json`, else 415.
- Each request ends in one JSON log line: method, path (never the query string), status,
  duration and the request, tenant and message IDs once known (NFR-OBS-02, FR-OPS-07).
- Ingestion: above WEBHOOK_MAX_IN_FLIGHT_REQUESTS in this process a request gets 503 at once,
  health checks excepted: waiting requests hold memory, and nothing else bounds them.
- Rate limits per source IP and per credential: excess gets 429 with Retry-After (FR-OPS-05).
- Portal responses send `Referrer-Policy: no-referrer` (FR-POR-01).
- Requests are counted and timed per route template and status for /metrics (FR-OPS-04).
"""

import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import nullcontext

from fastapi import FastAPI, Request, Response

from webhooks.api.errors import error_response, unavailable
from webhooks.api.rate_limit import WINDOW, buckets
from webhooks.core.ids import new_id
from webhooks.core.logging import bind
from webhooks.observability.metrics import observe_request

log = logging.getLogger("webhooks.access")

_BODY_METHODS = {"POST", "PUT", "PATCH"}
_HEALTH_PATHS = ("/healthz", "/readyz")


def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    return "transfer-encoding" in request.headers or (length is not None and length != "0")


async def _per_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    request.state.request_id = new_id("req")
    bind(request_id=request.state.request_id, tenant_id=None, message_id=None)
    slots = getattr(request.app.state, "request_slots", None)  # None: no limit (management)
    if slots is None or request.url.path in _HEALTH_PATHS:
        return await _handle(request, call_next, started)
    if slots.locked():  # refuse, never queue; nothing awaits before the acquire, so no race
        log.warning("too many requests in flight; request refused")
        return unavailable(request)
    async with slots:  # given back on success, error, disconnect and cancellation
        return await _handle(request, call_next, started)


async def _handle(
    request: Request, call_next: Callable[[Request], Awaitable[Response]], started: float
) -> Response:
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if request.method in _BODY_METHODS and _has_body(request) and media_type != "application/json":
        return error_response(request, "unsupported_media_type", "Send application/json.")
    limiter = getattr(request.app.state, "limiter", None)
    if limiter is not None and request.url.path not in _HEALTH_PATHS:
        for bucket, limit in buckets(request):
            retry_after = await limiter.hit(bucket, limit, WINDOW)
            if retry_after is not None:
                limited = error_response(request, "rate_limited", "Too many requests; slow down.")
                limited.headers["Retry-After"] = str(retry_after)
                return limited
    tracer = getattr(request.app.state, "tracer", None)
    span_ctx = (
        tracer.span(
            "http.request",
            {"http.method": request.method, "http.path": request.url.path},
            parent_traceparent=request.headers.get("traceparent"),
        )
        if tracer is not None
        else nullcontext()
    )
    with span_ctx as span:
        response = await call_next(request)
        if span is not None:
            span.set_attribute("http.status_code", response.status_code)
            if (tid := getattr(request.state, "tenant_id", None)) is not None:
                span.set_attribute("tenant_id", tid)
    response.headers["X-Request-Id"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    if getattr(request.state, "portal", False) or request.url.path.startswith("/portal"):
        response.headers["Referrer-Policy"] = "no-referrer"
    route = request.scope.get("route")
    observe_request(
        request.method,
        getattr(route, "path", "unmatched"),  # the template: bounded labels (NFR-OBS-03)
        response.status_code,
        time.perf_counter() - started,
    )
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
