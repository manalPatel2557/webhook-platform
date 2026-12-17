"""OpenTelemetry distributed tracing with strict secret/URL/body redaction (FR-OPS-08).

Spans only carry IDs, bounded metadata, HTTP status, error classes, and sanitized URLs
(scheme + host[:port] + path). Query strings, userinfo, headers, bodies, and secrets never
leave the process in span attributes or events.
"""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from webhooks.domain.ports import TraceSpan

_PROPAGATOR = TraceContextTextMapPropagator()
_ALLOWED_ATTRS = frozenset(
    {
        "tenant_id",
        "app_id",
        "message_id",
        "endpoint_id",
        "job_id",
        "attempt_number",
        "http.method",
        "http.path",
        "http.status_code",
        "url.target",
        "error_class",
        "destination.kind",
    }
)
_SECRET_RE = re.compile(r"wh(?:sec|sk|pk)_[A-Za-z0-9+/=]+")


def _safe_value(key: str, value: str | int | bool) -> str | int | bool | None:
    if key not in _ALLOWED_ATTRS:
        return None
    if isinstance(value, str):
        return _SECRET_RE.sub("[REDACTED]", value)
    return value


class _NoopSpan:
    def set_attribute(self, key: str, value: str | int | bool) -> None:
        return None


class NoopTracer:
    """Disabled tracer when WEBHOOK_OTEL_ENDPOINT is unset."""

    @contextmanager
    def span(
        self,
        name: str,
        attributes: dict[str, str | int | bool] | None = None,
        *,
        parent_traceparent: str | None = None,
    ) -> Iterator[TraceSpan]:
        yield _NoopSpan()

    def current_traceparent(self) -> str | None:
        return None


class _OtelSpanAdapter:
    def __init__(self, inner: trace.Span) -> None:
        self._inner = inner

    def set_attribute(self, key: str, value: str | int | bool) -> None:
        safe = _safe_value(key, value)
        if safe is not None:
            self._inner.set_attribute(key, safe)


class OtelTracer:
    """OpenTelemetry SDK tracer exporting over OTLP/HTTP (or custom exporter in tests)."""

    def __init__(
        self,
        service_name: str,
        endpoint: str | None = None,
        *,
        exporter: SpanExporter | None = None,
    ) -> None:
        resource = Resource.create({"service.name": service_name})
        self._provider = TracerProvider(resource=resource)
        if exporter is not None:
            self._provider.add_span_processor(SimpleSpanProcessor(exporter))
        elif endpoint:
            self._provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
            )
        self._tracer = self._provider.get_tracer(service_name)

    @contextmanager
    def span(
        self,
        name: str,
        attributes: dict[str, str | int | bool] | None = None,
        *,
        parent_traceparent: str | None = None,
    ) -> Iterator[TraceSpan]:
        ctx = (
            _PROPAGATOR.extract({"traceparent": parent_traceparent}) if parent_traceparent else None
        )
        # exception messages can carry SQL parameters or URLs with queries (FR-OPS-07)
        with self._tracer.start_as_current_span(
            name, context=ctx, record_exception=False, set_status_on_exception=False
        ) as raw:
            adapter = _OtelSpanAdapter(raw)
            for k, v in (attributes or {}).items():
                adapter.set_attribute(k, v)
            yield adapter

    def current_traceparent(self) -> str | None:
        carrier: dict[str, str] = {}
        _PROPAGATOR.inject(carrier)
        return carrier.get("traceparent")

    def shutdown(self) -> None:
        self._provider.shutdown()


@dataclass
class RecordedSpan:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    attributes: dict[str, str | int | bool] = field(default_factory=dict)

    def set_attribute(self, key: str, value: str | int | bool) -> None:
        safe = _safe_value(key, value)
        if safe is not None:
            self.attributes[key] = safe


class RecordingTracer:
    """In-process tracer for tests asserting trace propagation and attribute redaction."""

    def __init__(self) -> None:
        self.spans: list[RecordedSpan] = []
        self._stack: list[RecordedSpan] = []
        self._seq = 0

    @contextmanager
    def span(
        self,
        name: str,
        attributes: dict[str, str | int | bool] | None = None,
        *,
        parent_traceparent: str | None = None,
    ) -> Iterator[TraceSpan]:
        self._seq += 1
        trace_id = f"{self._seq:032x}"
        parent_id: str | None = None
        if self._stack:
            trace_id = self._stack[-1].trace_id
            parent_id = self._stack[-1].span_id
        elif parent_traceparent:
            parts = parent_traceparent.split("-")
            if len(parts) == 4 and len(parts[1]) == 32 and len(parts[2]) == 16:
                trace_id, parent_id = parts[1], parts[2]
        rec = RecordedSpan(name, trace_id, f"{self._seq:016x}", parent_id)
        for k, v in (attributes or {}).items():
            rec.set_attribute(k, v)
        self._stack.append(rec)
        try:
            yield rec
        finally:
            self._stack.pop()
            self.spans.append(rec)

    def current_traceparent(self) -> str | None:
        if not self._stack:
            return None
        top = self._stack[-1]
        return f"00-{top.trace_id}-{top.span_id}-01"


def tracer_from_env(service_name: str) -> OtelTracer | NoopTracer:
    endpoint = os.environ.get("WEBHOOK_OTEL_ENDPOINT", "").strip()
    if not endpoint:
        return NoopTracer()
    return OtelTracer(service_name, endpoint)
