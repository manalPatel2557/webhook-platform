"""Event type JSON schemas through the API (FR-APP-03): messages must match, bad schemas refused."""

import json

import pytest
from fastapi.testclient import TestClient

from .conftest import bearer, new_email, register
from .test_messages import Headers, _send

SCHEMA = {
    "type": "object",
    "required": ["invoice_id"],
    "properties": {"invoice_id": {"type": "string"}},
}


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


@pytest.fixture
def app_id(client: TestClient, owner: Headers) -> str:
    created = client.post("/v1/apps", json={"name": "Shop"}, headers=owner)
    app: str = created.json()["id"]
    return app


def _paid(data: object) -> str:
    return json.dumps({"event_type": "invoice.paid", "data": data})


def test_messages_must_match_the_event_type_schema(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    created = client.post(
        "/v1/event-types", json={"name": "invoice.paid", "schema": SCHEMA}, headers=owner
    )
    assert created.status_code == 201, created.text
    assert created.json()["schema"] == SCHEMA

    refused = _send(client, owner, app_id, _paid({"invoice_id": 42}))
    assert refused.status_code == 422
    [detail] = refused.json()["error"]["details"]
    assert (detail["field"], detail["code"]) == ("data.invoice_id", "schema_mismatch")
    assert _send(client, owner, app_id, _paid({"invoice_id": "in_1"})).status_code == 202

    removed = client.patch("/v1/event-types/invoice.paid", json={"schema": None}, headers=owner)
    assert removed.json()["schema"] is None
    assert _send(client, owner, app_id, _paid({"invoice_id": 42})).status_code == 202


def test_an_invalid_or_remote_schema_is_refused(client: TestClient, owner: Headers) -> None:
    for schema in (
        {"type": "nope"},
        {"$ref": "https://example.com/s.json"},
        {"type": "string", "pattern": "(?=a)a"},  # lookaround: no linear-time engine (P1-03)
    ):
        response = client.post(
            "/v1/event-types", json={"name": "a.b", "schema": schema}, headers=owner
        )
        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["code"] == "invalid_schema"
