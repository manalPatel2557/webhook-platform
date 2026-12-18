"""Prometheus metrics (FR-OPS-04, NFR-OBS-01, NFR-OBS-03).

Labels take only bounded values: method, route template, status code, error class, result and
breaker state; never tenant, endpoint or message IDs, so the series count stays small.
The API runs several uvicorn processes, so it uses prometheus_client's multiprocess mode
(PROMETHEUS_MULTIPROC_DIR on a tmpfs) and serves /metrics itself, which Caddy never forwards.
The worker serves /metrics on its own internal port.
"""

import os

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
    start_http_server,
)

REQUESTS = Counter("webhooks_http_requests_total", "API requests", ["method", "route", "status"])
REQUEST_SECONDS = Histogram("webhooks_http_request_seconds", "API latency", ["route"])
ATTEMPTS = Counter(
    "webhooks_delivery_attempts_total", "Delivery attempts", ["result", "error_class"]
)
ATTEMPT_SECONDS = Histogram(
    "webhooks_delivery_attempt_seconds",
    "Receiver latency per attempt",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15),
)
LAG_SECONDS = Histogram(
    "webhooks_delivery_lag_seconds",
    "Message accepted to attempt started",
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 300, 3600),
)
QUEUE_DEPTH = Gauge("webhooks_queue_jobs", "Jobs by status", ["status"], multiprocess_mode="max")
BREAKERS = Gauge(
    "webhooks_endpoint_breakers", "Endpoints by breaker state", ["state"], multiprocess_mode="max"
)


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    REQUESTS.labels(method, route, str(status)).inc()
    REQUEST_SECONDS.labels(route).observe(seconds)


class PrometheusDeliveryMetrics:
    """The worker's DeliveryMetrics port."""

    def attempt(self, error_class: str | None, seconds: float | None, lag: float) -> None:
        ATTEMPTS.labels("success" if error_class is None else "failure", error_class or "").inc()
        if seconds is not None:
            ATTEMPT_SECONDS.observe(seconds)
        LAG_SECONDS.observe(max(lag, 0.0))

    def queue(self, depth: dict[str, int], breakers: dict[str, int]) -> None:
        # the query names only what exists now; a gauge keeps its last value, so set the rest to 0
        for status in ("pending", "retrying", "in_flight"):
            QUEUE_DEPTH.labels(status).set(depth.get(status, 0))
        for state in ("closed", "open", "half_open"):
            BREAKERS.labels(state).set(breakers.get(state, 0))


def api_metrics() -> tuple[bytes, str]:
    """The /metrics body of the API: all its processes' samples when multiprocess mode is on."""
    registry = CollectorRegistry()
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        multiprocess.MultiProcessCollector(registry)  # type: ignore[no-untyped-call]
        return generate_latest(registry), CONTENT_TYPE_LATEST
    from prometheus_client import REGISTRY

    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


def serve_worker_metrics(port: int) -> None:
    start_http_server(port)
