"""NFR-OBS-01: the queue gauges show the queue as it is now."""

from prometheus_client import REGISTRY

from webhooks.observability.metrics import PrometheusDeliveryMetrics


def test_an_emptied_queue_and_closed_breakers_read_zero() -> None:
    metrics = PrometheusDeliveryMetrics()
    metrics.queue({"pending": 7, "in_flight": 2}, {"open": 3})
    metrics.queue({}, {"closed": 3})

    def value(name: str, **labels: str) -> float | None:
        return REGISTRY.get_sample_value(name, labels)

    assert [
        value("webhooks_queue_jobs", status=s) for s in ("pending", "retrying", "in_flight")
    ] == [0, 0, 0]
    assert value("webhooks_endpoint_breakers", state="open") == 0
    assert value("webhooks_endpoint_breakers", state="closed") == 3
