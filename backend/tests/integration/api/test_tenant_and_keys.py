"""Routes 5-9 end to end: tenant settings and API keys (FR-KEY-01 to 03, FR-AUTH-05, C.8.2)."""

import asyncio
import re

import asyncpg
import pytest
from fastapi.testclient import TestClient

from ..conftest import _url
from .conftest import bearer, new_email, register


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    """A registered owner: their session token and tenant ID."""
    body = register(client, new_email()).json()
    return {"token": body["session_token"], "tenant": body["tenant"]["id"]}


def _as(owner: dict[str, str]) -> dict[str, str]:
    return bearer(owner["token"], owner["tenant"])


def _create_key(client: TestClient, owner: dict[str, str], **body: object) -> dict[str, object]:
    body = {"name": "ci", "scopes": ["messages:write"], **body}
    response = client.post("/v1/api-keys", json=body, headers=_as(owner))
    assert response.status_code == 201, response.text
    created: dict[str, object] = response.json()
    return created


def test_owner_reads_and_changes_tenant_settings(client: TestClient, owner: dict[str, str]) -> None:
    tenant = client.get("/v1/tenant", headers=_as(owner)).json()
    assert tenant == {
        "id": owner["tenant"],
        "name": "Acme",
        "status": "active",
        "response_capture": False,
        "created_at": tenant["created_at"],
        "encrypt_payloads": False,
        "plan": "free",  # FR-BIL-02: no limits until the operator sets a plan
        "monthly_message_limit": None,
        "application_limit": None,
        "endpoint_limit": None,
    }
    changed = client.patch("/v1/tenant", json={"response_capture": True}, headers=_as(owner))
    assert changed.status_code == 200
    assert changed.json()["response_capture"] is True
    assert changed.json()["name"] == "Acme"  # fields left out keep their value


def test_tenant_patch_rejects_unknown_fields(client: TestClient, owner: dict[str, str]) -> None:
    response = client.patch("/v1/tenant", json={"status": "deleting"}, headers=_as(owner))
    assert response.status_code == 422


def test_x_tenant_id_must_name_a_tenant_of_the_user(
    client: TestClient, owner: dict[str, str]
) -> None:
    other = register(client, new_email()).json()["tenant"]["id"]
    response = client.get("/v1/tenant", headers=bearer(owner["token"], other))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_a_member"
    assert client.get("/v1/tenant", headers=bearer(owner["token"])).status_code == 422


def test_created_key_is_shown_once_and_listed_by_prefix(
    client: TestClient, owner: dict[str, str]
) -> None:
    created = _create_key(client, owner, scopes=["messages:write", "endpoints:read"])
    key_id = created["id"]
    assert re.fullmatch(rf"whk_{key_id}_[A-Za-z0-9_-]{{43}}", str(created["key"]))
    assert created["prefix"] == f"whk_{key_id}"
    assert created["scopes"] == ["endpoints:read", "messages:write"]

    listed = client.get("/v1/api-keys", headers=_as(owner)).json()
    assert listed["next_cursor"] is None
    assert [k["id"] for k in listed["data"]] == [key_id]
    assert "key" not in listed["data"][0]


@pytest.mark.parametrize("scopes", [[], ["messages:write", "root"], ["portal:read"]])
def test_key_scopes_must_be_known(
    client: TestClient, owner: dict[str, str], scopes: list[str]
) -> None:
    response = client.post("/v1/api-keys", json={"name": "x", "scopes": scopes}, headers=_as(owner))
    assert response.status_code == 422


def test_an_api_key_cannot_manage_keys(client: TestClient, owner: dict[str, str]) -> None:
    key = str(_create_key(client, owner)["key"])
    response = client.get("/v1/api-keys", headers=bearer(key, owner["tenant"]))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_revoke_marks_the_key_and_is_audited_once(
    client: TestClient, owner: dict[str, str]
) -> None:
    key_id = str(_create_key(client, owner)["id"])
    for _ in range(2):  # revoking twice is harmless
        assert client.delete(f"/v1/api-keys/{key_id}", headers=_as(owner)).status_code == 204
    listed = client.get("/v1/api-keys", headers=_as(owner)).json()["data"]
    assert listed[0]["revoked_at"] is not None

    async def actions() -> list[str]:
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
        try:
            rows = await conn.fetch(
                "SELECT action FROM audit_events WHERE target_id = $1 ORDER BY id", key_id
            )
        finally:
            await conn.close()
        return [r["action"] for r in rows]

    assert asyncio.run(actions()) == ["api_key.created", "api_key.revoked"]


def test_another_tenants_key_looks_missing(client: TestClient, owner: dict[str, str]) -> None:
    key_id = _create_key(client, owner)["id"]
    stranger = register(client, new_email()).json()
    headers = bearer(stranger["session_token"], stranger["tenant"]["id"])
    assert client.delete(f"/v1/api-keys/{key_id}", headers=headers).status_code == 404
    assert client.get("/v1/api-keys", headers=headers).json()["data"] == []
    assert client.delete("/v1/api-keys/key_missing", headers=_as(owner)).status_code == 404


def test_only_the_owner_changes_settings(client: TestClient, owner: dict[str, str]) -> None:
    viewer = register(client, new_email()).json()

    async def add_viewer() -> None:
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
        try:
            await conn.execute(
                "INSERT INTO memberships (tenant_id, user_id, role) VALUES ($1, $2, 'viewer')",
                owner["tenant"],
                viewer["user"]["id"],
            )
        finally:
            await conn.close()

    asyncio.run(add_viewer())
    headers = bearer(viewer["session_token"], owner["tenant"])
    assert client.get("/v1/tenant", headers=headers).status_code == 200
    response = client.patch("/v1/tenant", json={"name": "Mine"}, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
