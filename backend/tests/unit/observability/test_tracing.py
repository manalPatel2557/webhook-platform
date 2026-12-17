"""OpenTelemetry tracing and strict redaction tests (FR-OPS-08)."""

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from webhooks.domain.delivery import redact_url
from webhooks.observability.tracing import (
    NoopTracer,
    OtelTracer,
    RecordingTracer,
)


def test_redact_url_strips_query_fragment_and_userinfo() -> None:
    dirty = "https://user:pass@hooks.example.com:8443/in/hook?token=whsec_secret&sig=1#frag"
    assert redact_url(dirty) == "https://hooks.example.com:8443/in/hook"
    assert redact_url("https://example.com/a?b=c") == "https://example.com/a"


def test_noop_tracer_emits_no_traceparent() -> None:
    t = NoopTracer()
    with t.span("http.request", {"http.method": "POST"}) as sp:
        sp.set_attribute("tenant_id", "ten_1")
        assert t.current_traceparent() is None


def test_recording_tracer_propagates_traceparent_and_blocks_secrets() -> None:
    tracer = RecordingTracer()
    with tracer.span(
        "http.request",
        {"tenant_id": "ten_1", "webhook-signature": "v1,deadbeef", "body": '{"secret":"x"}'},
    ):
        tp = tracer.current_traceparent()
        assert tp is not None
    assert tp is not None
    with tracer.span(
        "worker.deliver",
        {
            "job_id": "job_1",
            "url.target": redact_url("https://example.com/cb?api_key=whsec_abcd1234"),
            "authorization": "Bearer secret",
        },
        parent_traceparent=tp,
    ):
        pass
    assert len(tracer.spans) == 2
    api_span, worker_span = tracer.spans
    assert worker_span.trace_id == api_span.trace_id
    assert worker_span.parent_span_id == api_span.span_id
    assert "webhook-signature" not in api_span.attributes
    assert "body" not in api_span.attributes
    assert "authorization" not in worker_span.attributes
    assert worker_span.attributes["url.target"] == "https://example.com/cb"


def test_otel_tracer_with_in_memory_exporter_propagates_and_redacts() -> None:
    exporter = InMemorySpanExporter()
    tracer = OtelTracer("webhook-test", exporter=exporter)
    try:
        with tracer.span("ingestion.store", {"tenant_id": "ten_1", "raw_secret": "whsec_xyz"}):
            tp = tracer.current_traceparent()
            assert tp is not None
            assert tp.startswith("00-")
        with tracer.span("worker.deliver", {"job_id": "job_1"}, parent_traceparent=tp):
            pass
    finally:
        tracer.shutdown()
    finished = exporter.get_finished_spans()
    assert len(finished) == 2
    ing, wrk = finished
    assert wrk.context is not None
    assert ing.context is not None
    assert wrk.context.trace_id == ing.context.trace_id
    assert wrk.parent is not None
    assert wrk.parent.span_id == ing.context.span_id
    assert "raw_secret" not in (ing.attributes or {})


def test_otel_tracer_never_exports_exception_text() -> None:
    exporter = InMemorySpanExporter()
    tracer = OtelTracer("webhook-test", exporter=exporter)
    try:
        with pytest.raises(RuntimeError), tracer.span("worker.deliver"):
            raise RuntimeError("https://x.example/cb?token=whsec_leak")
    finally:
        tracer.shutdown()
    (span,) = exporter.get_finished_spans()
    assert not span.events
    assert "whsec_leak" not in str(span.status.description)
