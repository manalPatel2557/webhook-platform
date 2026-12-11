"""Routes 19-25 end to end (FR-END-01 to 03, 09, 10, FR-SEC-01 deferred to block 7, T9)."""

import asyncio
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from webhooks.core.ids import new_id

from ..conftest import _url
from .conftest import bearer, new_email, register

Headers = dict[str, str]
URL = "https://hooks.example.com/billing"


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    headers = bearer(body["session_token"], body["tenant"]["id"])
    for name in ("invoice.paid", "invoice.voided"):
        client.post("/v1/event-types", json={"name": name}, headers=headers)
    return headers


@pytest.fixture
def app_id(client: TestClient, owner: Headers) -> str:
    created = client.post("/v1/apps", json={"name": "Shop", "external_id": "cust_1"}, headers=owner)
    app: str = created.json()["id"]
    return app


def _create(client: TestClient, owner: Headers, app: str, **body: Any) -> Any:
    body = {"url": URL, "filters": ["invoice.*"], **body}
    return client.post(f"/v1/apps/{app}/endpoints", json=body, headers=owner)


def _sql(query: str, *args: object) -> Any:
    async def run() -> Any:
        conn = await asyncpg.connect(_url("OWNER", "webhooks_test").replace("+asyncpg", ""))
        try:
            return await conn.fetch(query, *args)
        finally:
            await conn.close()

    return asyncio.run(run())


def test_create_and_read(client: TestClient, owner: Headers, app_id: str) -> None:
    response = _create(
        client, owner, app_id, description="Billing", filters=["invoice.paid", "*", "invoice.paid"]
    )
    assert response.status_code == 201, response.text
    endpoint = response.json()
    assert response.headers["location"] == f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    assert endpoint["id"].startswith("ep_")
    assert (endpoint["url"], endpoint["filters"], endpoint["enabled"]) == (
        URL,
        ["*", "invoice.paid"],  # duplicates dropped, sorted
        True,
    )
    by_external_id = client.get(f"/v1/apps/cust_1/endpoints/{endpoint['id']}", headers=owner)
    assert by_external_id.json() == endpoint
    page = client.get(f"/v1/apps/{app_id}/endpoints", headers=owner).json()
    assert [e["id"] for e in page["data"]] == [endpoint["id"]]


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("https://internal.example.com/hook", "url_not_allowed"),
        ("https://169.254.169.254/latest/meta-data", "url_not_allowed"),
        ("https://2130706433/", "url_not_allowed"),
        ("https://user:pw@hooks.example.com/", "url_not_allowed"),
        ("https://unknown.example.com/", "url_not_allowed"),
        ("http://hooks.example.com/", "https_required"),
    ],
)
def test_urls_are_checked(
    client: TestClient, owner: Headers, app_id: str, url: str, code: str
) -> None:
    response = _create(client, owner, app_id, url=url)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_development_mode_allows_http(
    client: TestClient, owner: Headers, app_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from webhooks.api.main import create_app

    from .conftest import fake_resolve

    monkeypatch.setenv("WEBHOOK_DEV_MODE", "true")
    with TestClient(create_app(None, fake_resolve)) as dev:
        assert _create(dev, owner, app_id, url="http://hooks.example.com/").status_code == 201
        assert _create(dev, owner, app_id, url="http://10.0.0.5/").status_code == 422


def test_filters_are_checked(client: TestClient, owner: Headers, app_id: str) -> None:
    bad = _create(client, owner, app_id, filters=["invoice.paid", "invoice*", ""])
    assert bad.status_code == 422
    details = bad.json()["error"]["details"]
    assert [(d["field"], d["code"]) for d in details] == [
        ("filters[1]", "invalid_filter"),
        ("filters[2]", "invalid_filter"),
    ]
    assert _create(client, owner, app_id, filters=[]).status_code == 422

    unknown = _create(client, owner, app_id, filters=["order.*", "invoice.piad"])
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "unknown_event_type"
    assert unknown.json()["error"]["details"][0]["field"] == "filters[0]"  # sorted list

    client.delete("/v1/event-types/invoice.voided", headers=owner)  # archived: unknown too
    archived = _create(client, owner, app_id, filters=["invoice.voided"])
    assert archived.json()["error"]["code"] == "unknown_event_type"


def test_patch(client: TestClient, owner: Headers, app_id: str) -> None:
    endpoint = _create(client, owner, app_id, description="old").json()
    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    changed = client.patch(path, json={"filters": ["invoice.paid"]}, headers=owner).json()
    assert (changed["filters"], changed["description"], changed["url"]) == (
        ["invoice.paid"],
        "old",
        URL,
    )
    cleared = client.patch(path, json={"description": None}, headers=owner).json()
    assert cleared["description"] is None
    moved = client.patch(path, json={"url": "https://hooks.example.com/v2"}, headers=owner)
    assert moved.json()["url"] == "https://hooks.example.com/v2"
    private = client.patch(path, json={"url": "https://internal.example.com/"}, headers=owner)
    assert private.status_code == 422
    assert client.get(path, headers=owner).json()["url"] == "https://hooks.example.com/v2"


def _waiting_job(tenant: str, app: str, endpoint: str, status: str = "pending") -> str:
    message, job = new_id("msg"), new_id("job")
    _sql(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
        " VALUES ($1, $2, $3, 'invoice.paid', '\\x7b7d', 2)",
        tenant,
        message,
        app,
    )
    _sql(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " VALUES ($1, $2, $3, $4, $5)",
        tenant,
        job,
        message,
        endpoint,
        status,
    )
    return job


def _job(job: str) -> tuple[str, str | None]:
    row = _sql("SELECT status, cancel_reason FROM delivery_jobs WHERE id = $1", job)[0]
    return row["status"], row["cancel_reason"]


def test_disable_cancels_waiting_jobs_and_enable_restores(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()
    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    tenant = owner["X-Tenant-Id"]
    pending = _waiting_job(tenant, app_id, endpoint["id"])
    retrying = _waiting_job(tenant, app_id, endpoint["id"], "retrying")

    disabled = client.post(f"{path}/disable", headers=owner).json()
    assert (disabled["enabled"], disabled["disabled_reason"]) == (False, "manual")
    assert disabled["disabled_at"] is not None
    assert _job(pending) == _job(retrying) == ("cancelled", "endpoint_disabled")

    _sql(
        "UPDATE endpoints SET gate_not_before = now() + interval '1 hour' WHERE id = $1",
        endpoint["id"],
    )
    enabled = client.post(f"{path}/enable", headers=owner).json()
    assert (enabled["enabled"], enabled["disabled_reason"], enabled["throttled_until"]) == (
        True,
        None,
        None,
    )


def test_delete_hides_the_endpoint_and_frees_quota(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()
    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    job = _waiting_job(owner["X-Tenant-Id"], app_id, endpoint["id"])
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 404
    assert client.get(f"/v1/apps/{app_id}/endpoints", headers=owner).json()["data"] == []
    assert _job(job) == ("cancelled", "endpoint_disabled")
    assert client.delete(path, headers=owner).status_code == 404


def test_quota_is_50_per_application(client: TestClient, owner: Headers, app_id: str) -> None:
    for _ in range(50):
        assert _create(client, owner, app_id).status_code == 201
    over = _create(client, owner, app_id)
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "quota_exceeded"
    first = client.get(f"/v1/apps/{app_id}/endpoints", params={"limit": 1}, headers=owner)
    victim = first.json()["data"][0]["id"]
    client.delete(f"/v1/apps/{app_id}/endpoints/{victim}", headers=owner)
    assert _create(client, owner, app_id).status_code == 201  # deleted ones do not count


def test_archiving_the_app_disables_its_endpoints(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()
    job = _waiting_job(owner["X-Tenant-Id"], app_id, endpoint["id"])
    assert client.delete(f"/v1/apps/{app_id}", headers=owner).status_code == 204
    row = _sql("SELECT enabled, disabled_reason FROM endpoints WHERE id = $1", endpoint["id"])[0]
    assert (row["enabled"], row["disabled_reason"]) == (False, "application_archived")
    assert _job(job) == ("cancelled", "endpoint_disabled")
    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    assert client.get(path, headers=owner).status_code == 404


def test_another_tenant_or_app_cannot_reach_it(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()
    other_app = client.post("/v1/apps", json={"name": "Other"}, headers=owner).json()["id"]
    wrong_app = f"/v1/apps/{other_app}/endpoints/{endpoint['id']}"
    assert client.get(wrong_app, headers=owner).status_code == 404

    stranger_body = register(client, new_email()).json()
    stranger = bearer(stranger_body["session_token"], stranger_body["tenant"]["id"])
    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    assert client.get(path, headers=stranger).status_code == 404
    assert client.post(f"{path}/disable", headers=stranger).status_code == 404
    assert _create(client, stranger, app_id).status_code == 404


def test_keys_need_the_endpoint_scopes(client: TestClient, owner: Headers, app_id: str) -> None:
    created = client.post(
        "/v1/api-keys", json={"name": "r", "scopes": ["endpoints:read"]}, headers=owner
    ).json()
    reader = bearer(created["key"])
    assert client.get(f"/v1/apps/{app_id}/endpoints", headers=reader).status_code == 200
    assert _create(client, reader, app_id).status_code == 403


def test_a_cursor_is_bound_to_its_application(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    for _ in range(2):
        _create(client, owner, app_id)
    other_app = client.post("/v1/apps", json={"name": "Other"}, headers=owner).json()["id"]
    cursor = client.get(f"/v1/apps/{app_id}/endpoints", params={"limit": 1}, headers=owner).json()[
        "next_cursor"
    ]
    response = client.get(
        f"/v1/apps/{other_app}/endpoints", params={"cursor": cursor}, headers=owner
    )
    assert response.json()["error"]["code"] == "cursor_mismatch"
