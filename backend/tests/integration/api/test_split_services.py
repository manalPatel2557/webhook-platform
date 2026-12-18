"""Split API service routing and failure-isolation tests (NFR-SCAL-03)."""

import asyncio
import base64
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from webhooks.api.main import create_app

from .conftest import _url, fake_resolve, register_owner


@pytest.fixture
def split_env(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = tmp_path / "master.key"
    key.write_text(base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", _url("APP", "webhooks_test"))
    monkeypatch.setenv("WEBHOOK_CURSOR_KEY", "test-cursor-key-" + "x" * 32)
    monkeypatch.setenv("WEBHOOK_MASTER_KEY_FILE", str(key))


def test_split_ingestion_and_management_apps_isolate_routes(
    split_env: None, client: TestClient
) -> None:
    owner, _ = register_owner(client)
    app_id = client.post("/v1/apps", json={"name": "Split"}, headers=owner).json()["id"]
    client.post("/v1/event-types", json={"name": "split.ping"}, headers=owner)
    ingest_app = create_app(role="ingestion", resolve=fake_resolve)
    mgmt_app = create_app(role="management", resolve=fake_resolve)

    with TestClient(ingest_app) as ingest_client, TestClient(mgmt_app) as mgmt_client:
        # Ingestion accepts message POST even independently of management endpoints.
        sent = ingest_client.post(
            f"/v1/apps/{app_id}/messages",
            json={"event_type": "split.ping", "data": {"ok": True}},
            headers=owner,
        )
        assert sent.status_code == 202, sent.text

        # Ingestion does NOT serve management/control-plane routes.
        assert ingest_client.post("/v1/apps", json={"name": "Nope"}, headers=owner).status_code in (
            404,
            405,
        )
        assert ingest_client.get("/v1/audit-events", headers=owner).status_code == 404

        # Management serves CRUD & log reads, NOT ingestion POST.
        listed = mgmt_client.get(f"/v1/apps/{app_id}/messages", headers=owner)
        assert listed.status_code == 200
        assert len(listed.json()["data"]) == 1
        rejected = mgmt_client.post(
            f"/v1/apps/{app_id}/messages",
            json={"event_type": "split.ping", "data": {}},
            headers=owner,
        )
        assert rejected.status_code in (404, 405)


def test_the_request_limit_applies_to_ingestion_only(
    split_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WEBHOOK_MAX_IN_FLIGHT_REQUESTS", "1")
    ingest_app = create_app(role="ingestion", resolve=fake_resolve)
    mgmt_app = create_app(role="management", resolve=fake_resolve)
    with TestClient(ingest_app) as ingest_client, TestClient(mgmt_app) as mgmt_client:
        path = "/v1/apps/x/messages"
        assert ingest_client.post(path, json={}).status_code == 401
        asyncio.run(ingest_app.state.request_slots.acquire())  # the one slot is taken
        assert ingest_client.post(path, json={}).status_code == 503
        assert ingest_client.get("/healthz").status_code == 200
        assert mgmt_client.get("/v1/apps").status_code == 401
        assert not hasattr(mgmt_app.state, "request_slots")
