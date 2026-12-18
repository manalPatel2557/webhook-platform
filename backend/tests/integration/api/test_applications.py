"""Routes 10-14, API key authentication and signed cursors end to end (FR-APP-01, FR-KEY-03,
FR-AUTH-05, FR-API-02, C.8.2, C.8.4)."""

import asyncio
from datetime import timedelta

import asyncpg
import pytest
from fastapi.testclient import TestClient

from ..conftest import _url
from .conftest import MovableClock, bearer, new_email, register

Headers = dict[str, str]


@pytest.fixture
def owner(client: TestClient) -> Headers:
    """Session headers of a registered owner, acting in their tenant."""
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


def _key(client: TestClient, owner: Headers, *scopes: str) -> Headers:
    body = {"name": "test", "scopes": list(scopes)}
    created = client.post("/v1/api-keys", json=body, headers=owner).json()
    return bearer(created["key"])


def _create(client: TestClient, headers: Headers, name: str = "Shop", **extra: str) -> dict:  # type: ignore[type-arg]
    response = client.post("/v1/apps", json={"name": name, **extra}, headers=headers)
    assert response.status_code == 201, response.text
    created: dict = response.json()  # type: ignore[type-arg]
    return created


def _as_owner(sql: str, *args: str) -> None:
    async def run() -> None:
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
        try:
            await conn.execute(sql, *args)
        finally:
            await conn.close()

    asyncio.run(run())


def test_an_app_is_found_by_id_and_by_external_id(client: TestClient, owner: Headers) -> None:
    response = client.post(
        "/v1/apps", json={"name": "Shop", "external_id": "cust_42"}, headers=owner
    )
    assert response.status_code == 201
    app = response.json()
    assert response.headers["location"] == f"/v1/apps/{app['id']}"
    assert app["id"].startswith("app_")
    assert client.get(f"/v1/apps/{app['id']}", headers=owner).json() == app
    assert client.get("/v1/apps/cust_42", headers=owner).json() == app


def test_an_external_id_is_unique_per_tenant(client: TestClient, owner: Headers) -> None:
    first = _create(client, owner, external_id="cust_42")
    again = client.post("/v1/apps", json={"name": "B", "external_id": "cust_42"}, headers=owner)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "conflict"
    assert client.get("/v1/apps/cust_42", headers=owner).json()["id"] == first["id"]

    other_tenant = bearer(*_session_and_tenant(client))
    _create(client, other_tenant, external_id="cust_42")  # another tenant may use it

    # D2: archiving frees external_id so a new active application can reuse it.
    assert client.delete(f"/v1/apps/{first['id']}", headers=owner).status_code == 204
    reused = _create(client, owner, name="Reborn", external_id="cust_42")
    assert reused["id"] != first["id"]
    assert client.get("/v1/apps/cust_42", headers=owner).json()["id"] == reused["id"]


def _session_and_tenant(client: TestClient) -> tuple[str, str]:
    body = register(client, new_email()).json()
    return body["session_token"], body["tenant"]["id"]


@pytest.mark.parametrize(
    "body",
    [{"name": ""}, {"name": "A", "external_id": "app_x"}, {"name": "A", "external_id": ""}],
)
def test_app_fields_are_validated(client: TestClient, owner: Headers, body: dict) -> None:  # type: ignore[type-arg]
    assert client.post("/v1/apps", json=body, headers=owner).status_code == 422


def test_patch_renames_and_sets_or_clears_the_external_id(
    client: TestClient, owner: Headers
) -> None:
    app = _create(client, owner, external_id="cust_1")
    path = f"/v1/apps/{app['id']}"
    renamed = client.patch(path, json={"name": "Renamed"}, headers=owner).json()
    assert (renamed["name"], renamed["external_id"]) == ("Renamed", "cust_1")

    cleared = client.patch(path, json={"external_id": None}, headers=owner).json()
    assert (cleared["name"], cleared["external_id"]) == ("Renamed", None)
    assert client.get("/v1/apps/cust_1", headers=owner).status_code == 404

    _create(client, owner, external_id="cust_2")
    taken = client.patch(path, json={"external_id": "cust_2"}, headers=owner)
    assert taken.status_code == 409


def test_delete_archives_the_app(client: TestClient, owner: Headers) -> None:
    app = _create(client, owner, external_id="cust_9")
    assert client.delete("/v1/apps/cust_9", headers=owner).status_code == 204
    assert client.get(f"/v1/apps/{app['id']}", headers=owner).status_code == 404
    assert client.get("/v1/apps", headers=owner).json()["data"] == []
    assert client.delete(f"/v1/apps/{app['id']}", headers=owner).status_code == 404


def test_another_tenants_app_looks_missing(client: TestClient, owner: Headers) -> None:
    app = _create(client, owner, external_id="cust_5")
    stranger = bearer(*_session_and_tenant(client))
    for ref in (app["id"], "cust_5"):
        assert client.get(f"/v1/apps/{ref}", headers=stranger).status_code == 404
        assert (
            client.patch(f"/v1/apps/{ref}", json={"name": "x"}, headers=stranger).status_code == 404
        )
        assert client.delete(f"/v1/apps/{ref}", headers=stranger).status_code == 404
    assert client.get(f"/v1/apps/{app['id']}", headers=owner).status_code == 200


def test_a_session_must_name_its_tenant(client: TestClient, owner: Headers) -> None:
    headers = {"Authorization": owner["Authorization"]}
    response = client.get("/v1/apps", headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_api_keys_act_within_their_scopes(client: TestClient, owner: Headers) -> None:
    writer = _key(client, owner, "applications:write")
    reader = _key(client, owner, "applications:read")
    other = _key(client, owner, "messages:write")

    app = _create(client, writer)
    assert client.get(f"/v1/apps/{app['id']}", headers=writer).status_code == 200  # write ⊇ read
    assert client.get("/v1/apps", headers=reader).status_code == 200
    for headers, method, path in [
        (reader, "POST", "/v1/apps"),
        (reader, "DELETE", f"/v1/apps/{app['id']}"),
        (other, "GET", "/v1/apps"),
    ]:
        response = client.request(method, path, json={"name": "x"}, headers=headers)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"


def test_a_key_acts_only_in_its_own_tenant(client: TestClient, owner: Headers) -> None:
    key = _key(client, owner, "applications:read")
    _, other_tenant = _session_and_tenant(client)
    stranger_app = _create(client, bearer(*_session_and_tenant(client)))
    headers = {**key, "X-Tenant-Id": other_tenant}  # ignored: the key fixes the tenant
    assert client.get("/v1/apps", headers=headers).json()["data"] == []
    assert client.get(f"/v1/apps/{stranger_app['id']}", headers=key).status_code == 404


def test_use_is_recorded_and_revocation_is_immediate(client: TestClient, owner: Headers) -> None:
    key = _key(client, owner, "applications:read")
    assert client.get("/v1/apps", headers=key).status_code == 200
    listed = client.get("/v1/api-keys", headers=owner).json()["data"][0]
    assert listed["last_used_at"] is not None

    assert client.delete(f"/v1/api-keys/{listed['id']}", headers=owner).status_code == 204
    response = client.get("/v1/apps", headers=key)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_a_deleting_tenants_keys_stop_working(client: TestClient, owner: Headers) -> None:
    key = _key(client, owner, "applications:read")
    _as_owner(
        "UPDATE tenants SET status = 'deleting', deletion_requested_at = now() WHERE id = $1",
        owner["X-Tenant-Id"],
    )
    assert client.get("/v1/apps", headers=key).status_code == 401  # DB-17


@pytest.mark.parametrize(
    "token",
    [
        "whk_garbage",
        "whk_key_01JF3Q8V0Z6G2N8M4B7K5C1D9E_" + "a" * 43,  # well-formed, unknown
    ],
)
def test_bad_keys_are_unauthenticated(client: TestClient, token: str) -> None:
    response = client.get("/v1/apps", headers=bearer(token))
    assert response.status_code == 401


def test_a_right_key_id_with_a_wrong_secret_fails(client: TestClient, owner: Headers) -> None:
    key = _key(client, owner, "applications:read")["Authorization"].removeprefix("Bearer ")
    forged = key[:-43] + ("A" if key[-43] != "A" else "B") + key[-42:]
    assert client.get("/v1/apps", headers=bearer(forged)).status_code == 401


def test_pages_cover_every_app_once_newest_first(client: TestClient, owner: Headers) -> None:
    ids = [_create(client, owner, name=f"A{i}")["id"] for i in range(5)]
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get("/v1/apps", params=params, headers=owner).json()
        assert len(page["data"]) <= 2
        seen += [a["id"] for a in page["data"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    # the frozen test clock gives every app the same created_at: the ID breaks the tie
    assert seen == sorted(ids, reverse=True)


def test_cursors_are_bound_signed_and_expire(
    client: TestClient, owner: Headers, clock: MovableClock
) -> None:
    key = _key(client, owner, "applications:read")  # keys do not expire, sessions do
    for i in range(2):
        _create(client, owner, name=f"A{i}")
    cursor = client.get("/v1/apps", params={"limit": 1}, headers=key).json()["next_cursor"]

    def code(path: str, value: str, headers: Headers) -> str:
        response = client.get(path, params={"cursor": value}, headers=headers)
        assert response.status_code == 400
        error: str = response.json()["error"]["code"]
        return error

    assert code("/v1/api-keys", cursor, owner) == "cursor_mismatch"
    assert code("/v1/apps", cursor[:-2] + ("AA" if cursor[-2:] != "AA" else "BB"), key) == (
        "invalid_cursor"
    )
    clock.at += timedelta(hours=25)
    assert code("/v1/apps", cursor, key) == "invalid_cursor"


@pytest.mark.parametrize("limit", [0, 101])
def test_limit_is_1_to_100(client: TestClient, owner: Headers, limit: int) -> None:
    assert client.get("/v1/apps", params={"limit": limit}, headers=owner).status_code == 422
