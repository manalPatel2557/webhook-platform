"""A TestClient on the real app and database, with a clock the test can move."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from webhooks.api.main import create_app
from webhooks.core.ids import new_id

from ..conftest import _url

PASSWORD = "correct horse battery"


class MovableClock:
    def __init__(self) -> None:
        self.at = datetime.now(UTC)

    def now(self) -> datetime:
        return self.at


@pytest.fixture
def clock() -> MovableClock:
    return MovableClock()


@pytest.fixture
def client(
    database: None, monkeypatch: pytest.MonkeyPatch, clock: MovableClock
) -> Iterator[TestClient]:
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", _url("APP", "webhooks_test"))
    monkeypatch.setenv("WEBHOOK_CURSOR_KEY", "test-cursor-key-" + "x" * 32)
    with TestClient(create_app(clock)) as client:  # runs the lifespan: engine and services
        yield client


def new_email() -> str:
    return new_id("usr").lower() + "@example.com"


def register(client: TestClient, email: str, tenant_name: str = "Acme") -> Response:
    return client.post(
        "/v1/auth/register",
        json={"email": email, "password": PASSWORD, "tenant_name": tenant_name},
    )


def bearer(token: str, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id:
        headers["X-Tenant-Id"] = tenant_id
    return headers
