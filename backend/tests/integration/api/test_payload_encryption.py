"""Payload encryption at rest through the API (FR-SEC-05): sealed when the tenant turns it on,
opened for the reader. The worker side is in db/test_sealed_delivery.py."""

import json

import pytest
from fastapi.testclient import TestClient

from .conftest import bearer, new_email, register
from .test_messages import Headers, _send, _sql


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


@pytest.fixture
def app_id(client: TestClient, owner: Headers) -> str:
    created = client.post("/v1/apps", json={"name": "Shop"}, headers=owner)
    app: str = created.json()["id"]
    return app


def test_payloads_are_sealed_at_rest_when_the_tenant_turns_it_on(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    client.post("/v1/event-types", json={"name": "invoice.paid"}, headers=owner)
    changed = client.patch("/v1/tenant", json={"encrypt_payloads": True}, headers=owner)
    assert changed.json()["encrypt_payloads"] is True

    message = json.dumps({"event_type": "invoice.paid", "data": {"invoice_id": "in_secret"}})
    accepted = _send(client, owner, app_id, message).json()
    [row] = _sql("SELECT body, body_size, body_nonce FROM messages WHERE id = $1", accepted["id"])
    assert row["body_nonce"] is not None
    assert b"in_secret" not in bytes(row["body"])
    assert len(bytes(row["body"])) == row["body_size"] + 16  # the GCM tag

    shown = client.get(f"/v1/apps/{app_id}/messages/{accepted['id']}", headers=owner)
    assert shown.status_code == 200
    assert shown.json()["body"]["data"] == {"invoice_id": "in_secret"}  # opened for the reader
