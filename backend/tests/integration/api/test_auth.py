"""Routes 1-4 end to end on real PostgreSQL as webhook_app (FR-AUTH-01, DB-14, C.8.2)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from .conftest import PASSWORD as _PASSWORD
from .conftest import MovableClock
from .conftest import bearer as _bearer
from .conftest import new_email as _email
from .conftest import register as _register


def test_register_creates_user_tenant_owner_and_session(client: TestClient) -> None:
    email = _email()
    response = _register(client, email.upper())
    assert response.status_code == 201
    assert response.headers["location"] == "/v1/auth/me"
    body = response.json()
    assert body["user"]["email"] == email  # stored normalised
    assert body["tenant"]["name"] == "Acme"
    assert body["session_token"].startswith("whs_")
    assert body["expires_at"].endswith("Z")

    me = client.get("/v1/auth/me", headers=_bearer(body["session_token"]))
    assert me.status_code == 200
    assert me.json()["memberships"] == [
        {"tenant_id": body["tenant"]["id"], "tenant_name": "Acme", "role": "owner"}
    ]


def test_email_registered_twice_is_a_conflict(client: TestClient) -> None:
    email = _email()
    assert _register(client, email).status_code == 201
    response = _register(client, " " + email.upper())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"email": "a@x.io", "password": "short", "tenant_name": "A"}, "password"),
        ({"email": "a@x.io", "password": "x" * 129, "tenant_name": "A"}, "password"),
        ({"email": "not-an-email", "password": _PASSWORD, "tenant_name": "A"}, "email"),
        ({"email": "a@x.io", "password": _PASSWORD, "tenant_name": ""}, "tenant_name"),
        ({"email": "a@x.io", "password": _PASSWORD, "tenant_name": "A", "role": "x"}, "role"),
    ],
)
def test_register_validates_its_fields(
    client: TestClient, body: dict[str, str], field: str
) -> None:
    response = client.post("/v1/auth/register", json=body)
    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == [field]


def test_login_lists_memberships(client: TestClient) -> None:
    email = _email()
    tenant = _register(client, email).json()["tenant"]
    response = client.post("/v1/auth/login", json={"email": email, "password": _PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["session_token"].startswith("whs_")
    assert [m["tenant_id"] for m in body["memberships"]] == [tenant["id"]]


def test_wrong_password_and_unknown_email_fail_the_same_way(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    wrong = client.post("/v1/auth/login", json={"email": email, "password": "wrong password!"})
    unknown = client.post("/v1/auth/login", json={"email": _email(), "password": _PASSWORD})
    for response in (wrong, unknown):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer nonsense"},
        {"Authorization": "Bearer whs_unknown"},
        {"Authorization": "Basic dXNlcjpwYXNz"},
    ],
)
def test_me_needs_a_valid_session(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get("/v1/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_logout_revokes_the_session(client: TestClient) -> None:
    token = _register(client, _email()).json()["session_token"]
    assert client.post("/v1/auth/logout", headers=_bearer(token)).status_code == 204
    assert client.get("/v1/auth/me", headers=_bearer(token)).status_code == 401
    assert client.post("/v1/auth/logout", headers=_bearer(token)).status_code == 401


def test_access_token_expires_after_fifteen_minutes(
    client: TestClient, clock: MovableClock
) -> None:
    # FR-AUTH-03 (V1.1) shortened the access token from one hour to 15 minutes
    token = _register(client, _email()).json()["session_token"]
    clock.at += timedelta(minutes=14)
    assert client.get("/v1/auth/me", headers=_bearer(token)).status_code == 200
    clock.at += timedelta(minutes=2)
    assert client.get("/v1/auth/me", headers=_bearer(token)).status_code == 401
