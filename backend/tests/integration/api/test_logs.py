"""Routes 28-31 end to end: the delivery log (FR-LOG-01, FR-LOG-02, FR-LOG-06, DB-07).

Messages are sent through the API; job states and attempts are then set as the owner, as the
worker would have left them.
"""

import io
import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from webhooks.core.ids import new_id
from webhooks.core.logging import handler

from .conftest import bearer, new_email, register
from .test_messages import Headers, _endpoint, _sql

_FINISH = (
    "UPDATE delivery_jobs SET status = $2, finished_at = now(), attempt_count = 1"
    " WHERE message_id = $1"
)
_ATTEMPT = (
    "INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number,"
    " fencing_token, worker_id, started_at, finished_at, status_code, latency_ms, error_class,"
    " response_headers_safe)"
    " SELECT tenant_id, $2, id, endpoint_id, $3, 1, 'w1', now() - $4 * interval '1 s', now(),"
    " $5, 40, $6, $7"
    " FROM delivery_jobs WHERE message_id = $1"
)


def shop_owner(client: TestClient) -> Headers:
    """A new tenant's owner, with event types and an application called shop."""
    body = register(client, new_email()).json()
    headers = bearer(body["session_token"], body["tenant"]["id"])
    for name in ("invoice.paid", "user.created"):
        client.post("/v1/event-types", json={"name": name}, headers=headers)
    client.post("/v1/apps", json={"name": "Shop", "external_id": "shop"}, headers=headers)
    _sql("SELECT * FROM maintain_attempt_partitions(current_date, 1, 90)")
    return headers


@pytest.fixture
def owner(client: TestClient) -> Headers:
    return shop_owner(client)


def _send(client: TestClient, owner: Headers, event_type: str, data: str = "{}") -> str:
    body = f'{{"event_type": "{event_type}", "data": {data}}}'
    response = client.post(
        "/v1/apps/shop/messages",
        content=body,
        headers=owner | {"Content-Type": "application/json"},
    )
    assert response.status_code == 202, response.text
    message: str = response.json()["id"]
    return message


def _list(client: TestClient, owner: Headers, **params: Any) -> Any:
    response = client.get("/v1/apps/shop/messages", params=params, headers=owner)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def four(client: TestClient, owner: Headers) -> dict[str, str]:
    """One message in each status, sent oldest first."""
    endpoint = _endpoint(client, owner, "shop", ["invoice.*"])
    sent = {
        "no_endpoints": _send(client, owner, "user.created"),
        "pending": _send(client, owner, "invoice.paid"),
        "succeeded": _send(client, owner, "invoice.paid"),
        "failed": _send(client, owner, "invoice.paid"),
    }
    _sql(_FINISH, sent["succeeded"], "succeeded")
    _sql(_FINISH, sent["failed"], "dead")
    return sent | {"endpoint": endpoint}


def test_list_derives_status_and_never_returns_bodies(
    client: TestClient, owner: Headers, four: dict[str, str]
) -> None:
    listed = _list(client, owner)["data"]
    assert [m["id"] for m in listed] == [
        four["failed"],
        four["succeeded"],
        four["pending"],
        four["no_endpoints"],
    ]  # newest first
    assert [m["status"] for m in listed] == ["failed", "succeeded", "pending", "no_endpoints"]
    assert set(listed[0]) == {"id", "event_type", "created_at", "body_size", "status"}
    assert listed[0]["body_size"] > 0
    for status in ("pending", "failed", "succeeded", "no_endpoints"):
        assert [m["id"] for m in _list(client, owner, status=status)["data"]] == [four[status]]
    assert len(_list(client, owner, event_type="invoice.paid")["data"]) == 3


def test_list_filters_by_time_and_pages(
    client: TestClient, owner: Headers, four: dict[str, str]
) -> None:
    _sql("UPDATE messages SET created_at = '2026-01-01T00:00:00Z' WHERE id = $1", four["pending"])
    old = _list(client, owner, until="2026-06-01T00:00:00Z")["data"]
    assert [m["id"] for m in old] == [four["pending"]]
    recent = _list(client, owner, since="2026-06-01T00:00:00Z")["data"]
    assert four["pending"] not in [m["id"] for m in recent]

    first = _list(client, owner, limit=2)
    second = _list(client, owner, limit=2, cursor=first["next_cursor"])
    ids = [m["id"] for m in first["data"] + second["data"]]
    assert sorted(ids) == sorted(
        four[s] for s in ("pending", "succeeded", "failed", "no_endpoints")
    )
    assert second["next_cursor"] is None
    other = client.get(
        "/v1/apps/shop/messages",
        params={"cursor": first["next_cursor"], "status": "failed"},
        headers=owner,
    )
    assert other.status_code == 400  # a cursor works only for the list it came from


def test_detail_shows_the_exact_stored_body_and_each_delivery(
    client: TestClient, owner: Headers
) -> None:
    endpoint = _endpoint(client, owner, "shop", ["*"])
    data = '{"amount": 12345678901234567891, "rate": 0.1000000000000000055511151231257827}'
    message = _send(client, owner, "invoice.paid", data)
    response = client.get(f"/v1/apps/shop/messages/{message}", headers=owner)
    assert response.status_code == 200, response.text
    assert b'"amount":12345678901234567891' in response.content  # every digit kept (DB-07)
    assert b'"rate":0.1000000000000000055511151231257827' in response.content
    detail = response.json()
    assert (detail["id"], detail["status"], detail["body"]["type"]) == (
        message,
        "pending",
        "invoice.paid",
    )
    [delivery] = detail["deliveries"]
    assert (delivery["endpoint_id"], delivery["status"], delivery["attempt_count"]) == (
        endpoint,
        "pending",
        0,
    )
    assert delivery["next_attempt_at"] is not None
    _sql(_FINISH, message, "succeeded")
    [done] = client.get(f"/v1/apps/shop/messages/{message}", headers=owner).json()["deliveries"]
    assert (done["status"], done["next_attempt_at"]) == ("succeeded", None)


def test_attempts_of_a_message_and_of_an_endpoint(
    client: TestClient, owner: Headers, four: dict[str, str]
) -> None:
    failed, ok = new_id("att"), new_id("att")
    _sql(
        _ATTEMPT,
        four["failed"],
        failed,
        1,
        30,
        503,
        "http",
        '{"retry-after":"60","x-request-id":"req_1"}',
    )
    _sql(_ATTEMPT, four["succeeded"], ok, 1, 20, 200, None, None)

    response = client.get(f"/v1/apps/shop/messages/{four['failed']}/attempts", headers=owner)
    assert response.status_code == 200, response.text
    [attempt] = response.json()["data"]
    assert (attempt["id"], attempt["message_id"], attempt["endpoint_id"]) == (
        failed,
        four["failed"],
        four["endpoint"],
    )
    assert (attempt["status_code"], attempt["error_class"], attempt["latency_ms"]) == (
        503,
        "http",
        40,
    )
    assert attempt["response_excerpt"] is None
    assert attempt["response_headers_safe"] == {"retry-after": "60", "x-request-id": "req_1"}

    path = f"/v1/apps/shop/endpoints/{four['endpoint']}/attempts"
    assert [a["id"] for a in client.get(path, headers=owner).json()["data"]] == [ok, failed]
    for status, expected in (("succeeded", [ok]), ("failed", [failed])):
        listed = client.get(path, params={"status": status}, headers=owner).json()["data"]
        assert [a["id"] for a in listed] == expected
    first = client.get(path, params={"limit": 1}, headers=owner).json()
    second = client.get(path, params={"limit": 1, "cursor": first["next_cursor"]}, headers=owner)
    assert [a["id"] for a in second.json()["data"]] == [failed]


def test_ids_from_another_application_or_tenant_are_not_found(
    client: TestClient, owner: Headers, four: dict[str, str]
) -> None:
    client.post("/v1/apps", json={"name": "Other", "external_id": "other"}, headers=owner)
    paths = [
        f"/v1/apps/other/messages/{four['pending']}",
        f"/v1/apps/other/messages/{four['pending']}/attempts",
        f"/v1/apps/other/endpoints/{four['endpoint']}/attempts",
        "/v1/apps/shop/messages/msg_00000000000000000000000000",
        "/v1/apps/nope/messages",
    ]
    for path in paths:
        assert client.get(path, headers=owner).status_code == 404, path

    stranger = register(client, new_email()).json()
    theirs = bearer(stranger["session_token"], stranger["tenant"]["id"])
    client.post("/v1/apps", json={"name": "Shop", "external_id": "shop"}, headers=theirs)
    assert _list(client, theirs)["data"] == []  # RLS: their "shop" is not ours
    assert (
        client.get(f"/v1/apps/shop/messages/{four['pending']}", headers=theirs).status_code == 404
    )


def test_reading_the_log_needs_messages_read(client: TestClient, owner: Headers) -> None:
    def key(scope: str) -> Headers:
        body = {"name": scope, "scopes": [scope]}
        return bearer(client.post("/v1/api-keys", json=body, headers=owner).json()["key"])

    assert client.get("/v1/apps/shop/messages", headers=key("endpoints:read")).status_code == 403
    assert client.get("/v1/apps/shop/messages", headers=key("messages:read")).status_code == 200
    # each :write scope includes its :read scope (C.8.2)
    assert client.get("/v1/apps/shop/messages", headers=key("messages:write")).status_code == 200


def test_bad_filters_are_rejected(client: TestClient, owner: Headers) -> None:
    for params in ({"status": "lost"}, {"since": "2026-01-01T00:00:00"}, {"limit": 101}):
        response = client.get("/v1/apps/shop/messages", params=params, headers=owner)
        assert response.status_code == 422, (params, response.text)
    assert json.loads(client.get("/v1/apps/shop/messages", headers=owner).content)["data"] == []


def test_each_request_logs_one_json_line_with_its_ids(client: TestClient, owner: Headers) -> None:
    stream = io.StringIO()
    out = handler(stream)
    root = logging.getLogger()
    level = root.level
    root.addHandler(out)
    root.setLevel(logging.INFO)
    try:
        sent = client.post(
            "/v1/apps/shop/messages",
            json={"event_type": "invoice.paid", "data": {}},
            headers=owner,
        )
        listed = client.get("/v1/apps/shop/messages?limit=1&secret=abc", headers=owner)
        read = client.get(f"/v1/apps/shop/messages/{sent.json()['id']}", headers=owner)
    finally:
        root.removeHandler(out)
        root.setLevel(level)
    access = [
        line
        for line in map(json.loads, stream.getvalue().splitlines())
        if line["logger"] == "webhooks.access"
    ]
    by_request = {line["request_id"]: line for line in access}
    send_line = by_request[sent.headers["X-Request-Id"]]
    assert send_line["tenant_id"] == owner["X-Tenant-Id"]
    assert send_line["message_id"] == sent.json()["id"]
    assert send_line["status"] == 202
    list_line = by_request[listed.headers["X-Request-Id"]]
    assert list_line["message"] == "GET /v1/apps/shop/messages 200"
    assert by_request[read.headers["X-Request-Id"]]["message_id"] == sent.json()["id"]
    assert "abc" not in stream.getvalue()
