"""Routes 19-26 end to end (FR-END-01 to 03, 09, 10, FR-SEC-01, 03, NFR-SEC-04, T9, T14)."""

import asyncio
import base64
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
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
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
    assert endpoint["signing"] == [{"version": 1, "scheme": "v1", "valid_until": None}]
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


def _reveal(client: TestClient, headers: Headers, app: str, endpoint: str) -> Any:
    return client.get(f"/v1/apps/{app}/endpoints/{endpoint}/secret", headers=headers)


def test_secret_is_revealed_sealed_and_audited(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()
    response = _reveal(client, owner, app_id, endpoint["id"])
    assert response.status_code == 200, response.text
    [version] = response.json()["data"]
    assert (version["version"], version["scheme"], version["valid_until"]) == (1, "v1", None)
    assert version["secret"].startswith("whsec_")
    raw = base64.b64decode(version["secret"].removeprefix("whsec_"), validate=True)
    assert len(raw) == 32
    assert _reveal(client, owner, app_id, endpoint["id"]).json()["data"] == [version]  # stable

    [row] = _sql(
        "SELECT ciphertext, nonce, wrapped_data_key, data_key_id FROM endpoint_secrets"
        " WHERE endpoint_id = $1",
        endpoint["id"],
    )
    assert raw not in row["ciphertext"] + row["wrapped_data_key"]  # T14
    assert len(row["nonce"]) == 12
    assert row["data_key_id"].startswith("local:")

    audit = _sql(
        "SELECT actor_type, target_type FROM audit_events"
        " WHERE action = 'secret.revealed' AND target_id = $1",
        endpoint["id"],
    )
    assert [tuple(a) for a in audit] == [("user", "endpoint")] * 2


def test_reveal_needs_its_scope_and_the_right_tenant(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    endpoint = _create(client, owner, app_id).json()["id"]
    reader = bearer(
        client.post(
            "/v1/api-keys", json={"name": "r", "scopes": ["endpoints:write"]}, headers=owner
        ).json()["key"]
    )
    assert _reveal(client, reader, app_id, endpoint).status_code == 403
    revealer = bearer(
        client.post(
            "/v1/api-keys", json={"name": "s", "scopes": ["secrets:reveal"]}, headers=owner
        ).json()["key"]
    )
    assert _reveal(client, revealer, app_id, endpoint).status_code == 200
    assert [
        tuple(a)
        for a in _sql(
            "SELECT actor_type FROM audit_events WHERE action = 'secret.revealed'"
            " AND target_id = $1",
            endpoint,
        )
    ] == [("api_key",)]

    stranger_body = register(client, new_email()).json()
    stranger = bearer(stranger_body["session_token"], stranger_body["tenant"]["id"])
    assert _reveal(client, stranger, app_id, endpoint).status_code == 404
    client.delete(f"/v1/apps/{app_id}/endpoints/{endpoint}", headers=owner)
    assert _reveal(client, owner, app_id, endpoint).status_code == 404


def test_each_endpoint_gets_its_own_secret(client: TestClient, owner: Headers, app_id: str) -> None:
    secrets = {
        _reveal(client, owner, app_id, _create(client, owner, app_id).json()["id"]).json()["data"][
            0
        ]["secret"]
        for _ in range(2)
    }
    assert len(secrets) == 2


def _rotate(client: TestClient, headers: Headers, app: str, endpoint: str, **body: Any) -> Any:
    return client.post(
        f"/v1/apps/{app}/endpoints/{endpoint}/secret/rotate", json=body or None, headers=headers
    )


def test_rotation_keeps_the_old_secret_for_the_overlap(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    """FR-SEC-02: v2 is new and shown once; v1 stays valid for 24 hours; audited."""
    endpoint = _create(client, owner, app_id).json()["id"]
    rotated = _rotate(client, owner, app_id, endpoint)
    assert rotated.status_code == 200, rotated.text
    new = rotated.json()
    assert (new["version"], new["scheme"], new["valid_until"]) == (2, "v1", None)
    assert new["secret"].startswith("whsec_")
    old, current = _reveal(client, owner, app_id, endpoint).json()["data"]
    assert old["version"] == 1
    assert old["valid_until"] is not None
    assert current == new
    signing = client.get(f"/v1/apps/{app_id}/endpoints/{endpoint}", headers=owner).json()
    assert [s["version"] for s in signing["signing"]] == [1, 2]
    assert _sql(
        "SELECT 1 FROM audit_events WHERE action = 'secret.rotated' AND target_id = $1", endpoint
    )


def test_rotation_to_v2a_shows_only_the_public_key(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    """FR-SEC-07: whpk_ public key, the private key is never returned."""
    endpoint = _create(client, owner, app_id).json()["id"]
    new = _rotate(client, owner, app_id, endpoint, scheme="v2a").json()
    assert new["scheme"] == "v2a"
    assert new["secret"] is None
    assert len(base64.b64decode(new["public_key"].removeprefix("whpk_"), validate=True)) == 32
    revealed = _reveal(client, owner, app_id, endpoint).json()["data"]
    assert [v["scheme"] for v in revealed] == ["v1", "v2a"]
    assert revealed[1]["public_key"] == new["public_key"]
    assert revealed[1]["secret"] is None
    assert _rotate(client, owner, app_id, endpoint, scheme="v3").status_code == 422


def test_rotation_needs_the_reveal_scope(client: TestClient, owner: Headers, app_id: str) -> None:
    endpoint = _create(client, owner, app_id).json()["id"]
    writer = bearer(
        client.post(
            "/v1/api-keys", json={"name": "w", "scopes": ["endpoints:write"]}, headers=owner
        ).json()["key"]
    )
    assert _rotate(client, writer, app_id, endpoint).status_code == 403


# ---------------------------------------- after V1.1: FR-DEL-08, FR-END-04, FR-END-07, FR-LOG-05


def test_concurrency_and_rate_limit_are_set_and_changed(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    created = _create(client, owner, app_id).json()
    assert (created["max_in_flight"], created["rate_limit"]) == (10, None)
    path = f"/v1/apps/{app_id}/endpoints/{created['id']}"
    changed = client.patch(path, json={"max_in_flight": 3, "rate_limit": 5}, headers=owner)
    assert (changed.json()["max_in_flight"], changed.json()["rate_limit"]) == (3, 5)
    kept = client.patch(path, json={"description": "x"}, headers=owner).json()
    assert (kept["max_in_flight"], kept["rate_limit"]) == (3, 5)
    cleared = client.patch(path, json={"rate_limit": None}, headers=owner).json()
    assert cleared["rate_limit"] is None
    assert _create(client, owner, app_id, max_in_flight=101).status_code == 422


def test_the_operator_sets_the_endpoint_quota_per_application(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    _sql("UPDATE applications SET endpoint_quota = 1 WHERE id = $1", app_id)
    assert _create(client, owner, app_id).status_code == 201
    refused = _create(client, owner, app_id)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "quota_exceeded"


def test_the_attempt_stream_sends_events(
    client: TestClient, owner: Headers, app_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from webhooks.api.routes.v1 import attempts

    monkeypatch.setattr(attempts, "STREAM_FOR", 0.05)
    monkeypatch.setattr(attempts, "POLL", 0.01)
    endpoint = _create(client, owner, app_id).json()["id"]
    path = f"/v1/apps/{app_id}/endpoints/{endpoint}/attempts/stream"
    response = client.get(path, headers=owner)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert ": keep-alive" in response.text
    missing = client.get(f"/v1/apps/{app_id}/endpoints/ep_unknown/attempts/stream", headers=owner)
    assert missing.status_code == 404
