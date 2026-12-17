"""Routes 15-18 end to end (FR-APP-02, DB-02, FR-API-02)."""

import pytest
from fastapi.testclient import TestClient

from .conftest import bearer, new_email, register

Headers = dict[str, str]


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


def _create(client: TestClient, headers: Headers, name: str, **extra: str) -> None:
    response = client.post("/v1/event-types", json={"name": name, **extra}, headers=headers)
    assert response.status_code == 201, response.text


def _names(client: TestClient, headers: Headers, **params: str) -> list[str]:
    page = client.get("/v1/event-types", params=params, headers=headers).json()
    return [e["name"] for e in page["data"]]


def test_register_and_list(client: TestClient, owner: Headers) -> None:
    response = client.post(
        "/v1/event-types",
        json={"name": "invoice.paid", "description": "An invoice was paid"},
        headers=owner,
    )
    assert response.status_code == 201
    assert response.headers["location"] == "/v1/event-types/invoice.paid"
    body = response.json()
    assert (body["name"], body["description"], body["archived_at"]) == (
        "invoice.paid",
        "An invoice was paid",
        None,
    )
    assert _names(client, owner) == ["invoice.paid"]


@pytest.mark.parametrize(
    "name", ["invoice paid!", "", "invoice.", ".paid", "invoice..paid", "in-voice", "a" * 101]
)
def test_names_are_dot_separated_words(client: TestClient, owner: Headers, name: str) -> None:
    response = client.post("/v1/event-types", json={"name": name}, headers=owner)
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "name"


def test_a_name_is_registered_once_per_tenant(client: TestClient, owner: Headers) -> None:
    _create(client, owner, "invoice.paid")
    again = client.post("/v1/event-types", json={"name": "invoice.paid"}, headers=owner)
    assert again.status_code == 409
    other = register(client, new_email()).json()
    _create(client, bearer(other["session_token"], other["tenant"]["id"]), "invoice.paid")


def test_patch_changes_only_the_description(client: TestClient, owner: Headers) -> None:
    _create(client, owner, "user.created", description="old")
    path = "/v1/event-types/user.created"
    changed = client.patch(path, json={"description": "new"}, headers=owner)
    assert (changed.status_code, changed.json()["description"]) == (200, "new")
    cleared = client.patch(path, json={"description": None}, headers=owner)
    assert cleared.json()["description"] is None
    renamed = client.patch(path, json={"name": "user.made"}, headers=owner)
    assert renamed.status_code == 422
    missing = client.patch("/v1/event-types/nope", json={"description": "x"}, headers=owner)
    assert missing.status_code == 404


def test_archived_types_are_hidden_unless_asked_for(client: TestClient, owner: Headers) -> None:
    _create(client, owner, "order.placed")
    _create(client, owner, "order.shipped")
    assert client.delete("/v1/event-types/order.placed", headers=owner).status_code == 204

    assert _names(client, owner) == ["order.shipped"]
    page = client.get("/v1/event-types", params={"include_archived": "true"}, headers=owner).json()[
        "data"
    ]
    archived = {e["name"]: e["archived_at"] for e in page}
    assert archived["order.shipped"] is None
    assert archived["order.placed"] is not None

    assert client.delete("/v1/event-types/order.placed", headers=owner).status_code == 404
    patch = client.patch("/v1/event-types/order.placed", json={"description": "x"}, headers=owner)
    assert patch.status_code == 404

    # D2: POST of an archived name restores it (200) and applies the new description/schema;
    # POST of an active name still returns 409.
    restored = client.post(
        "/v1/event-types",
        json={"name": "order.placed", "description": "restored"},
        headers=owner,
    )
    assert restored.status_code == 200
    assert restored.json()["archived_at"] is None
    assert restored.json()["description"] == "restored"
    assert _names(client, owner) == ["order.shipped", "order.placed"]

    active_dup = client.post("/v1/event-types", json={"name": "order.placed"}, headers=owner)
    assert active_dup.status_code == 409


def test_another_tenants_types_look_missing(client: TestClient, owner: Headers) -> None:
    _create(client, owner, "secret.thing")
    other = register(client, new_email()).json()
    stranger = bearer(other["session_token"], other["tenant"]["id"])
    assert _names(client, stranger) == []
    assert client.delete("/v1/event-types/secret.thing", headers=stranger).status_code == 404


def test_pages_and_their_cursor_binding(client: TestClient, owner: Headers) -> None:
    names = [f"t.n{i}" for i in range(3)]
    for name in names:
        _create(client, owner, name)
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": "2"} | ({"cursor": cursor} if cursor else {})
        page = client.get("/v1/event-types", params=params, headers=owner).json()
        seen += [e["name"] for e in page["data"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == sorted(names, reverse=True)  # equal created_at: the name breaks the tie

    first = client.get("/v1/event-types", params={"limit": "1"}, headers=owner).json()
    response = client.get(
        "/v1/event-types",
        params={"cursor": first["next_cursor"], "include_archived": "true"},
        headers=owner,
    )
    assert response.json()["error"]["code"] == "cursor_mismatch"


def test_keys_need_the_event_types_scopes(client: TestClient, owner: Headers) -> None:
    created = client.post(
        "/v1/api-keys", json={"name": "r", "scopes": ["event_types:read"]}, headers=owner
    ).json()
    reader = bearer(created["key"])
    assert client.get("/v1/event-types", headers=reader).status_code == 200
    response = client.post("/v1/event-types", json={"name": "a.b"}, headers=reader)
    assert response.status_code == 403
