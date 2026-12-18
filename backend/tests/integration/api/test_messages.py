"""Route 27 end to end (FR-ING-01 to 06, DR-04, DR-06, DB-03, DB-07, T10): the M4 exit check."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import TimeoutError as PoolTimeout

from webhooks.api.main import create_app
from webhooks.db.session import SqlUnitOfWork

from ..conftest import _url
from .conftest import MovableClock, bearer, fake_resolve, new_email, register

Headers = dict[str, str]


def _sql(query: str, *args: object) -> Any:
    async def run() -> Any:
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
        try:
            return await conn.fetch(query, *args)
        finally:
            await conn.close()

    return asyncio.run(run())


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    headers = bearer(body["session_token"], body["tenant"]["id"])
    for name in ("invoice.paid", "invoice.voided", "user.created"):
        client.post("/v1/event-types", json={"name": name}, headers=headers)
    return headers


@pytest.fixture
def app_id(client: TestClient, owner: Headers) -> str:
    created = client.post("/v1/apps", json={"name": "Shop", "external_id": "shop"}, headers=owner)
    app: str = created.json()["id"]
    return app


def _endpoint(client: TestClient, owner: Headers, app: str, filters: list[str]) -> str:
    body = {"url": "https://hooks.example.com/h", "filters": filters}
    endpoint: str = client.post(f"/v1/apps/{app}/endpoints", json=body, headers=owner).json()["id"]
    return endpoint


def _send(
    client: TestClient, headers: Headers, app: str, content: bytes | str, key: str | None = None
) -> Any:
    extra = {"Content-Type": "application/json"} | ({"Idempotency-Key": key} if key else {})
    return client.post(f"/v1/apps/{app}/messages", content=content, headers=headers | extra)


PAID = json.dumps({"event_type": "invoice.paid", "data": {"invoice_id": "in_42", "amount": 12999}})


_COUNTS = {
    "messages": "SELECT count(*) FROM messages WHERE id = $1",
    "delivery_jobs": "SELECT count(*) FROM delivery_jobs WHERE message_id = $1",
}


def _count(table: str, message: str) -> int:
    return int(_sql(_COUNTS[table], message)[0][0])


def test_fan_out_to_matching_enabled_endpoints(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    matching = [
        _endpoint(client, owner, app_id, ["invoice.*"]),
        _endpoint(client, owner, app_id, ["*"]),
        _endpoint(client, owner, app_id, ["invoice.paid"]),
    ]
    _endpoint(client, owner, app_id, ["user.created"])  # filter does not match
    disabled = _endpoint(client, owner, app_id, ["*"])
    client.post(f"/v1/apps/{app_id}/endpoints/{disabled}/disable", headers=owner)

    response = _send(client, owner, "shop", PAID)  # the external ID works too
    assert response.status_code == 202, response.text
    accepted = response.json()
    assert accepted["id"].startswith("msg_")
    assert (accepted["event_type"], accepted["endpoints_matched"]) == ("invoice.paid", 3)
    assert "idempotent-replayed" not in response.headers
    jobs = _sql(
        "SELECT endpoint_id, status FROM delivery_jobs WHERE message_id = $1", accepted["id"]
    )
    assert sorted(j["endpoint_id"] for j in jobs) == sorted(matching)
    assert {j["status"] for j in jobs} == {"pending"}


def test_body_is_the_exact_envelope(client: TestClient, owner: Headers, app_id: str) -> None:
    content = '{"event_type": "invoice.paid", "data": {"big": 12345678901234567890123, "x": 1.10}}'
    accepted = _send(client, owner, app_id, content).json()
    [row] = _sql("SELECT body, body_size FROM messages WHERE id = $1", accepted["id"])
    body = bytes(row["body"]).decode()
    assert body == (
        f'{{"type":"invoice.paid","timestamp":"{accepted["created_at"]}",'
        '"data":{"big":12345678901234567890123,"x":1.10}}'
    )  # the sender's digits, not a float's (DB-07)
    assert row["body_size"] == len(body)


def test_same_key_replays_the_first_answer(client: TestClient, owner: Headers, app_id: str) -> None:
    first = _send(client, owner, app_id, PAID, key="ord-7781-paid")
    # same payload, other key order and whitespace: the same request (RFC 8785)
    again = _send(
        client,
        owner,
        app_id,
        '{ "data": {"amount": 12999,  "invoice_id": "in_42"}, "event_type": "invoice.paid" }',
        key="ord-7781-paid",
    )
    assert again.status_code == 202
    assert again.json() == first.json()
    assert again.headers["idempotent-replayed"] == "true"
    assert _count("messages", first.json()["id"]) == 1

    other = json.dumps({"event_type": "invoice.voided", "data": {"invoice_id": "in_42"}})
    conflict = _send(client, owner, app_id, other, key="ord-7781-paid")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"


def test_twenty_concurrent_duplicates_make_one_message(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    _endpoint(client, owner, app_id, ["*"])
    with ThreadPoolExecutor(20) as pool:
        responses = list(pool.map(lambda _: _send(client, owner, app_id, PAID, "xyz"), range(20)))
    assert {r.status_code for r in responses} == {202}
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    [message] = ids
    assert (_count("messages", message), _count("delivery_jobs", message)) == (1, 1)
    assert sum(r.headers.get("idempotent-replayed") == "true" for r in responses) == 19


def test_an_expired_key_can_be_used_again(
    client: TestClient, owner: Headers, app_id: str, clock: MovableClock
) -> None:
    # an API key, because the owner's session would expire with the clock move
    key = client.post(
        "/v1/api-keys", json={"name": "w", "scopes": ["messages:write"]}, headers=owner
    ).json()["key"]
    first = _send(client, bearer(key), app_id, PAID, key="k1").json()
    clock.at += timedelta(hours=24, seconds=1)
    second = _send(client, bearer(key), app_id, PAID, key="k1")
    assert second.status_code == 202
    assert "idempotent-replayed" not in second.headers
    assert second.json()["id"] != first["id"]
    assert _count("messages", first["id"]) == 1  # the old message is untouched (DR-06)


def test_keys_belong_to_one_tenant(client: TestClient, owner: Headers, app_id: str) -> None:
    first = _send(client, owner, app_id, PAID, key="shared").json()
    other = register(client, new_email()).json()
    stranger = bearer(other["session_token"], other["tenant"]["id"])
    client.post("/v1/event-types", json={"name": "invoice.paid"}, headers=stranger)
    their_app = client.post("/v1/apps", json={"name": "B"}, headers=stranger).json()["id"]
    theirs = _send(client, stranger, their_app, PAID, key="shared")
    assert theirs.status_code == 202
    assert theirs.json()["id"] != first["id"]  # T10
    assert _send(client, stranger, app_id, PAID).status_code == 404


@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        ('{"event_type": "invoice.paid", "data": "hello"}', 422, "validation_failed"),
        ('{"event_type": "invoice.paid", "data": {}, "extra": 1}', 422, "validation_failed"),
        ('{"event_type": "nope.unknown", "data": {}}', 422, "unknown_event_type"),
        ('{"event_type": "invoice.paid", "data": {"x": NaN}}', 400, "bad_request"),
        ('{"event_type": "invoice.paid", "data": {"x": "\\ud800"}}', 400, "bad_request"),
        ("{not json", 400, "bad_request"),
        # C.8.1, T20: duplicate keys and nesting deeper than 64 levels are refused
        ('{"event_type": "invoice.paid", "data": {"x": 1, "x": 2}}', 400, "bad_request"),
        (
            '{"event_type": "invoice.paid", "data": {"a": ' + "[" * 63 + "]" * 63 + "}}",
            400,
            "bad_request",
        ),
        (
            '{"event_type": "invoice.paid", "data": {"a": ' + "[" * 5000 + "]" * 5000 + "}}",
            400,
            "bad_request",
        ),
    ],
)
def test_invalid_messages_are_rejected(
    client: TestClient, owner: Headers, app_id: str, content: str, status: int, code: str
) -> None:
    response = _send(client, owner, app_id, content)
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    if code == "validation_failed" and "hello" in content:
        assert response.json()["error"]["details"][0]["field"] == "data"


def test_nesting_of_64_levels_is_accepted(client: TestClient, owner: Headers, app_id: str) -> None:
    # body object, data object and 62 arrays: 64 levels (C.8.1)
    content = '{"event_type": "invoice.paid", "data": {"a": ' + "[" * 62 + "]" * 62 + "}}"
    assert _send(client, owner, app_id, content).status_code == 202


def test_payload_size_limit(client: TestClient, owner: Headers, app_id: str) -> None:
    def message(size: int) -> str:
        return json.dumps({"event_type": "invoice.paid", "data": {"blob": "x" * size}})

    assert _send(client, owner, app_id, message(250_000)).status_code == 202
    for size in (262_100, 300_000):  # envelope just over 256 KB; request over the proxy limit
        response = _send(client, owner, app_id, message(size))
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"
    assert _sql("SELECT count(*) FROM messages WHERE body_size > 262144")[0][0] == 0


def test_bad_idempotency_key_and_missing_scope(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    assert _send(client, owner, app_id, PAID, key="x" * 256).status_code == 422
    reader = client.post(
        "/v1/api-keys", json={"name": "r", "scopes": ["endpoints:read"]}, headers=owner
    ).json()["key"]
    assert _send(client, bearer(reader), app_id, PAID, key="denied").status_code == 403
    # refused before any write (FR-AUTH-05): no message, no idempotency record
    tenant_id = owner["X-Tenant-Id"]
    assert _sql("SELECT count(*) FROM messages WHERE tenant_id = $1", tenant_id)[0][0] == 0
    records = _sql("SELECT count(*) FROM idempotency_records WHERE tenant_id = $1", tenant_id)
    assert records[0][0] == 0
    writer = client.post(
        "/v1/api-keys", json={"name": "w", "scopes": ["messages:write"]}, headers=owner
    ).json()["key"]
    assert _send(client, bearer(writer), app_id, PAID).status_code == 202


def test_every_connection_busy_is_503_not_500(
    owner: Headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    def busy(*_: object, **__: object) -> None:
        raise PoolTimeout("QueuePool limit reached")

    monkeypatch.setattr(SqlUnitOfWork, "begin", busy)  # what an exhausted pool raises
    with TestClient(create_app(None, fake_resolve), raise_server_exceptions=False) as full:
        response = _send(full, owner, "app_x", PAID)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "unavailable"


def test_database_down_is_503(owner: Headers, monkeypatch: pytest.MonkeyPatch) -> None:
    # nothing listens on port 1: every query fails to connect (FR-ING-03)
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", "postgresql+asyncpg://u:p@127.0.0.1:1/db")
    with TestClient(create_app(None, fake_resolve)) as down:
        response = _send(down, owner, "app_x", PAID)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "unavailable"
