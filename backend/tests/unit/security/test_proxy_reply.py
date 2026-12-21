"""The worker reads the egress proxy's reply strictly (P1-01, NFR-SEC-07, FR-DEL-03).

A reply that is not the proxy's own outcome must never count as a delivery."""

from typing import Any

import httpx
import pytest

from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.security import http_transport
from webhooks.security.http_transport import PinnedTransport, serialize_outcome

_RealClient = httpx.AsyncClient


def _proxy_answers(monkeypatch: pytest.MonkeyPatch, status: int, **reply: Any) -> None:
    """Every request the transport makes gets `status` with `reply` as the body."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/forward"
        return httpx.Response(status, **reply)

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return _RealClient(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(http_transport.httpx, "AsyncClient", client)


async def _send() -> Outcome:
    transport = PinnedTransport(egress_proxy_url="https://egress.internal:8443")
    return await transport.post(
        "https://example.com/hook", "93.184.216.34", {}, b"{}", capture=False
    )


@pytest.mark.parametrize("status", [401, 403, 404, 422, 302])
async def test_a_non_200_from_the_proxy_is_a_connect_failure(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    _proxy_answers(monkeypatch, status, json={"detail": "x"})
    outcome = await _send()
    assert outcome.error is ErrorClass.CONNECT


@pytest.mark.parametrize(
    "reply",
    [
        {"json": {"detail": "x"}},  # no `error`, no `status_code`: the audit's case
        {"json": {"error": None, "status_code": None}},  # claims success with no status
        {"json": {"error": None, "status_code": 404}},  # claims success with a non-2xx
        {"json": {"error": None, "status_code": "200"}},  # wrong type
        {"json": {"error": "no_such_class", "status_code": 500}},
        {"json": ["error", None]},
        {"json": {"error": None, "status_code": 200, "retry_after": 5}},  # bad field type
        {"json": {"error": None, "status_code": 200, "excerpt": {"a": 1}}},
        {"content": b"<html>gateway page</html>"},
    ],
)
async def test_a_200_that_is_not_an_outcome_is_a_connect_failure(
    monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any]
) -> None:
    _proxy_answers(monkeypatch, 200, **reply)
    outcome = await _send()
    assert outcome.error is ErrorClass.CONNECT


async def test_the_proxys_own_outcomes_pass_through(monkeypatch: pytest.MonkeyPatch) -> None:
    delivered = Outcome(12, None, 204, (), "Tue, 22 Dec 2026 10:00:00 GMT")
    _proxy_answers(monkeypatch, 200, json=serialize_outcome(delivered))
    assert await _send() == delivered

    failed = Outcome(9, ErrorClass.HTTP, 404, ("30",))
    _proxy_answers(monkeypatch, 200, json=serialize_outcome(failed))
    assert await _send() == failed


async def test_a_refusal_without_latency_keeps_its_class(monkeypatch: pytest.MonkeyPatch) -> None:
    # the proxy's SSRF refusal is serialised with latency_ms None (egress/main.py)
    _proxy_answers(monkeypatch, 200, json=serialize_outcome(Outcome(None, ErrorClass.SSRF_BLOCKED)))
    outcome = await _send()
    assert outcome.error is ErrorClass.SSRF_BLOCKED
    assert isinstance(outcome.latency_ms, int)


async def test_an_error_class_with_a_2xx_status_stays_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _proxy_answers(monkeypatch, 200, json={"error": "http", "status_code": 200})
    outcome = await _send()
    assert outcome.error is ErrorClass.HTTP
