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


def test_api_key_bucket_limits_per_key_and_metrics_stay_bounded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from .conftest import bearer, register_owner

    monkeypatch.setenv("WEBHOOK_RATE_KEY_PER_MIN", "2")
    monkeypatch.setenv("WEBHOOK_RATE_IP_PER_MIN", "100")
    client.app.state.limiter = _Limiter()  # type: ignore[attr-defined]
    owner, _ = register_owner(client)
    key = client.post(
        "/v1/api-keys", json={"name": "rl", "scopes": ["applications:read"]}, headers=owner
    ).json()["key"]
    assert client.get("/v1/apps", headers=bearer(key)).status_code == 200
    assert client.get("/v1/apps", headers=bearer(key)).status_code == 200
    assert client.get("/v1/apps", headers=bearer(key)).status_code == 429

    # FR-OPS-04: metrics use route templates, never raw app/tenant IDs.
    app_id = client.post("/v1/apps", json={"name": "M"}, headers=owner).json()["id"]
    client.get(f"/v1/apps/{app_id}", headers=owner)
    metrics_body = client.get("/metrics").text
    assert 'route="/v1/apps/{app}"' in metrics_body
    assert app_id not in metrics_body


def test_viewer_gets_403_on_every_write_route(client: TestClient) -> None:
    from .conftest import register_owner
    from .test_members import _join

    owner, _ = register_owner(client)
    app_id = client.post("/v1/apps", json={"name": "M"}, headers=owner).json()["id"]
    vh, _ = _join(client, owner, "viewer")
    for method, path, body in (
        ("POST", "/v1/apps", {"name": "X"}),
        ("PATCH", f"/v1/apps/{app_id}", {"name": "Y"}),
        ("DELETE", f"/v1/apps/{app_id}", None),
        ("POST", "/v1/event-types", {"name": "a.b"}),
        (
            "POST",
            f"/v1/apps/{app_id}/endpoints",
            {"url": "https://hooks.example.com/h", "filters": ["*"]},
        ),
        ("POST", f"/v1/apps/{app_id}/messages", {"event_type": "a.b", "data": {}}),
        ("POST", f"/v1/apps/{app_id}/portal-links", None),
        ("DELETE", "/v1/tenant", None),
    ):
        assert client.request(method, path, json=body, headers=vh).status_code == 403
