"""Route 32 end to end: replay (FR-LOG-03, DR-07, FR-END-09, C.8.3)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import bearer
from .test_logs import _FINISH, _send, shop_owner
from .test_messages import Headers, _endpoint, _sql

_JOBS = "SELECT endpoint_id, status, replay_of_job_id FROM delivery_jobs WHERE id = $1"


@pytest.fixture
def owner(client: TestClient) -> Headers:
    return shop_owner(client)


@pytest.fixture
def sent(client: TestClient, owner: Headers) -> dict[str, str]:
    """A message delivered to endpoints a and b; c subscribed only afterwards."""
    a = _endpoint(client, owner, "shop", ["*"])
    b = _endpoint(client, owner, "shop", ["*"])
    message = _send(client, owner, "invoice.paid", '{"n": 12345678901234567891}')
    _sql(_FINISH, message, "succeeded")
    c = _endpoint(client, owner, "shop", ["*"])
    return {"a": a, "b": b, "c": c, "message": message}


def _replay(
    client: TestClient, headers: Headers, message: str, endpoint: str | None = None
) -> httpx.Response:
    body = {"endpoint_id": endpoint} if endpoint else None
    return client.post(f"/v1/apps/shop/messages/{message}/replay", json=body, headers=headers)


def test_replay_to_one_endpoint_adds_a_linked_job_and_leaves_the_message(
    client: TestClient,
    owner: Headers,
    sent: dict[str, str],
) -> None:
    before = client.get(f"/v1/apps/shop/messages/{sent['message']}", headers=owner).content
    response = _replay(client, owner, sent["message"], sent["a"])
    assert response.status_code == 202, response.text
    [job] = response.json()["data"]
    assert job["endpoint_id"] == sent["a"]
    [row] = _sql(_JOBS, job["job_id"])
    assert (row["status"], row["endpoint_id"]) == ("pending", sent["a"])
    assert row["replay_of_job_id"] is not None  # the job it replays

    detail = client.get(f"/v1/apps/shop/messages/{sent['message']}", headers=owner).json()
    assert detail["status"] == "pending"
    assert len(detail["deliveries"]) == 3
    after = client.get(f"/v1/apps/shop/messages/{sent['message']}", headers=owner).content
    assert before.split(b'"body":')[1] == after.split(b'"body":')[1]  # DR-07: never edited
    audited = _sql(
        "SELECT actor_type FROM audit_events WHERE action = 'message.replayed' AND target_id = $1",
        sent["message"],
    )
    assert [r["actor_type"] for r in audited] == ["user"]


def test_replay_to_all_goes_to_original_enabled_endpoints_only(
    client: TestClient,
    owner: Headers,
    sent: dict[str, str],
) -> None:
    client.post(f"/v1/apps/shop/endpoints/{sent['b']}/disable", headers=owner)
    response = _replay(client, owner, sent["message"])
    assert response.status_code == 202, response.text
    # b is disabled; c never had the message (not today's subscriptions)
    assert [j["endpoint_id"] for j in response.json()["data"]] == [sent["a"]]


def test_replay_refusals(
    client: TestClient,
    owner: Headers,
    sent: dict[str, str],
) -> None:
    client.post(f"/v1/apps/shop/endpoints/{sent['b']}/disable", headers=owner)
    disabled = _replay(client, owner, sent["message"], sent["b"])
    assert (disabled.status_code, disabled.json()["error"]["code"]) == (409, "endpoint_disabled")

    never = _replay(client, owner, sent["message"], sent["c"])
    assert never.status_code == 422
    assert never.json()["error"]["details"][0]["field"] == "endpoint_id"

    unknown = _replay(client, owner, "msg_00000000000000000000000000")
    assert unknown.status_code == 404
    client.post("/v1/apps", json={"name": "Other", "external_id": "other"}, headers=owner)
    other_app = client.post(f"/v1/apps/other/messages/{sent['message']}/replay", headers=owner)
    assert other_app.status_code == 404


def test_replay_needs_replay_write(
    client: TestClient,
    owner: Headers,
    sent: dict[str, str],
) -> None:
    def key(scope: str) -> Headers:
        body = {"name": scope, "scopes": [scope]}
        return bearer(client.post("/v1/api-keys", json=body, headers=owner).json()["key"])

    assert _replay(client, key("messages:write"), sent["message"]).status_code == 403
    assert _replay(client, key("replay:write"), sent["message"]).status_code == 202
