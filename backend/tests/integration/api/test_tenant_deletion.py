"""Route 34 and the maintenance loop end to end (DB-17, DR-12, C.8.6 "Deleting", 5.9)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.api.main import create_app
from webhooks.db.session import SqlUnitOfWork
from webhooks.services.maintenance import MaintenanceService

from ..conftest import _url
from .conftest import bearer, fake_resolve, new_email, register
from .test_logs import _FINISH, _send, shop_owner
from .test_messages import _endpoint, _sql

_LEFT = """SELECT (SELECT count(*) FROM messages WHERE tenant_id = $1)
    + (SELECT count(*) FROM delivery_jobs WHERE tenant_id = $1)
    + (SELECT count(*) FROM endpoints WHERE tenant_id = $1)
    + (SELECT count(*) FROM applications WHERE tenant_id = $1)
    + (SELECT count(*) FROM event_types WHERE tenant_id = $1)
    + (SELECT count(*) FROM api_keys WHERE tenant_id = $1)
    + (SELECT count(*) FROM memberships WHERE tenant_id = $1) AS n"""


def _maintain() -> None:
    async def run() -> None:
        engine = create_async_engine(_url("WORKER", "webhooks_test"))
        try:
            await MaintenanceService(SqlUnitOfWork(engine), 30).run_once()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_deleting_a_tenant_stops_it_now_and_removes_it_later(client: TestClient) -> None:
    owner = shop_owner(client)
    tenant = owner["X-Tenant-Id"]
    key = client.post(
        "/v1/api-keys", json={"name": "k", "scopes": ["messages:write"]}, headers=owner
    )
    api = bearer(key.json()["key"])
    endpoint = _endpoint(client, owner, "shop", ["*"])
    done = _send(client, owner, "invoice.paid", "{}")
    _sql(_FINISH, done, "succeeded")
    waiting = _send(client, api, "invoice.paid", "{}")  # its job stays pending

    response = client.delete("/v1/tenant", headers=owner)
    assert response.status_code == 202, response.text
    assert response.json()["deletion_requested_at"]

    # from the request on: keys 401, members 403, nothing new delivered (8.9)
    assert client.get("/v1/apps", headers=api).status_code == 401
    assert client.get("/v1/tenant", headers=owner).json()["error"]["code"] == "not_a_member"
    assert client.delete("/v1/tenant", headers=owner).status_code == 403
    [ep] = _sql("SELECT enabled, disabled_reason FROM endpoints WHERE id = $1", endpoint)
    assert (ep["enabled"], ep["disabled_reason"]) == (False, "tenant_deleted")
    [job] = _sql("SELECT status FROM delivery_jobs WHERE message_id = $1", waiting)
    assert job["status"] == "cancelled"

    _maintain()
    assert _sql(_LEFT, tenant)[0]["n"] == 0
    [row] = _sql("SELECT name, status FROM tenants WHERE id = $1", tenant)
    assert (row["name"], row["status"]) == (None, "deleted")
    actions = {
        r["action"] for r in _sql("SELECT action FROM audit_events WHERE tenant_id = $1", tenant)
    }
    assert "tenant.deletion_requested" in actions  # the audit history stays


def test_only_the_owner_may_delete(client: TestClient) -> None:
    owner = shop_owner(client)
    email = new_email()
    other = register(client, email).json()
    [user] = _sql("SELECT id FROM users WHERE email = $1", email)
    _sql(
        "INSERT INTO memberships (tenant_id, user_id, role) VALUES ($1, $2, 'admin')",
        owner["X-Tenant-Id"],
        user["id"],
    )
    admin = bearer(other["session_token"], owner["X-Tenant-Id"])
    response = client.delete("/v1/tenant", headers=admin)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "forbidden")


@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
def test_probes_answer_without_authentication(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readyz_names_a_database_that_is_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", "postgresql+asyncpg://u:p@127.0.0.1:1/db")
    with TestClient(create_app(None, fake_resolve)) as down:
        assert down.get("/healthz").status_code == 200
        ready = down.get("/readyz")
    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable", "failing": ["postgres"]}
