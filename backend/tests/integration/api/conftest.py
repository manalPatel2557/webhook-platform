"""A TestClient on the real app and database, with a clock the test can move."""

import base64
import os
import socket
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from webhooks.api.main import create_app
from webhooks.core.ids import new_id

from ..conftest import _url

PASSWORD = "correct horse battery"

# Fake DNS for endpoint URL checks: tests never touch the network
DNS = {
    "hooks.example.com": ["93.184.216.34"],
    "s3.example.com": ["93.184.216.35"],
    "kafka.example.com": ["93.184.216.36"],
    "internal.example.com": ["10.0.0.5"],
}


async def fake_resolve(host: str, port: int) -> list[str]:
    if host not in DNS:
        raise socket.gaierror("no such host")
    return DNS[host]


class MovableClock:
    def __init__(self) -> None:
        self.at = datetime.now(UTC)

    def now(self) -> datetime:
        return self.at


@pytest.fixture
def clock() -> MovableClock:
    return MovableClock()


@pytest.fixture
def api_env(database: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The settings the API needs to start, with a master key of its own."""
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", _url("APP", "webhooks_test"))
    monkeypatch.setenv("WEBHOOK_CURSOR_KEY", "test-cursor-key-" + "x" * 32)
    master_key = tmp_path / "master.key"
    master_key.write_text(base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("WEBHOOK_MASTER_KEY_FILE", str(master_key))


@pytest.fixture
def client(api_env: None, clock: MovableClock) -> Iterator[TestClient]:
    # the with block runs the lifespan: engine and services
    with TestClient(create_app(clock, fake_resolve)) as client:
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


def register_owner(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    """A new tenant's owner: their session headers in that tenant, and the register body."""
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"]), body


def login(client: TestClient, email: str) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/v1/auth/login", json={"email": email, "password": PASSWORD}
    ).json()
    return body
