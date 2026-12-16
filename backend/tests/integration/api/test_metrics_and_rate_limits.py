"""Request metrics (FR-OPS-04) and API rate limits (FR-OPS-05) through the real app."""

import pytest
from fastapi.testclient import TestClient

from .conftest import PASSWORD, new_email


def test_metrics_count_requests_by_route_template(client: TestClient) -> None:
    client.get("/healthz")
    body = client.get("/metrics").text
    assert 'webhooks_http_requests_total{method="GET",route="/healthz",status="200"}' in body


class _Limiter:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    async def hit(self, bucket: str, limit: int, window: int) -> int | None:
        self.counts[bucket] = self.counts.get(bucket, 0) + 1
        return None if self.counts[bucket] <= limit else 42

    async def close(self) -> None:
        pass


def test_excess_requests_get_429_with_retry_after(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WEBHOOK_RATE_AUTH_PER_MIN", "3")
    client.app.state.limiter = _Limiter()  # type: ignore[attr-defined]
    login = {"email": new_email(), "password": PASSWORD}
    codes = [client.post("/v1/auth/login", json=login).status_code for _ in range(4)]
    assert codes[:3] == [401] * 3
    assert codes[3] == 429
    limited = client.post("/v1/auth/login", json=login)
    assert limited.headers["retry-after"] == "42"
    assert limited.json()["error"]["code"] == "rate_limited"
    assert client.get("/healthz").status_code == 200  # health checks are never limited
