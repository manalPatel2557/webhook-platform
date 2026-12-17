"""Members, roles and invitations end to end (FR-AUTH-04, FR-SEC-03)."""

import hashlib
from datetime import timedelta

from fastapi.testclient import TestClient

from .conftest import MovableClock, bearer, login, new_email, register, register_owner
from .test_messages import _sql

Headers = dict[str, str]
URL = "https://hooks.example.com/billing"


def _join(client: TestClient, owner: Headers, role: str) -> tuple[Headers, str]:
    email = new_email()
    register(client, email, "Other")
    invited = client.post(
        "/v1/members/invitations", json={"email": email, "role": role}, headers=owner
    )
    assert invited.status_code == 201, invited.text
    session = bearer(login(client, email)["session_token"])
    joined = client.post(
        "/v1/members/invitations/accept", json={"token": invited.json()["token"]}, headers=session
    )
    assert joined.status_code == 200, joined.text
    tenant = owner["X-Tenant-Id"]
    me = client.get("/v1/auth/me", headers=session).json()
    user_id = me["user"]["id"]
    return {**session, "X-Tenant-Id": tenant}, user_id


def test_viewers_read_but_cannot_reveal_write_or_manage(client: TestClient) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]
    endpoint = client.post(
        f"/v1/apps/{app}/endpoints", json={"url": URL, "filters": ["*"]}, headers=owner
    ).json()["id"]
    viewer, _ = _join(client, owner, "viewer")
    assert client.get(f"/v1/apps/{app}/endpoints", headers=viewer).status_code == 200
    assert (
        client.get(f"/v1/apps/{app}/endpoints/{endpoint}/secret", headers=viewer).status_code == 403
    )
    assert client.post("/v1/apps", json={"name": "x"}, headers=viewer).status_code == 403
    assert (
        client.post(
            "/v1/api-keys", json={"name": "k", "scopes": ["messages:read"]}, headers=viewer
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/members/invitations", json={"email": new_email(), "role": "viewer"}, headers=viewer
        ).status_code
        == 403
    )
    assert client.get("/v1/audit-events", headers=viewer).status_code == 403

    developer, _ = _join(client, owner, "developer")  # D3: developers may reveal
    assert (
        client.get(f"/v1/apps/{app}/endpoints/{endpoint}/secret", headers=developer).status_code
        == 200
    )


def test_roles_change_and_the_last_owner_stays(client: TestClient) -> None:
    owner, body = register_owner(client)
    admin, admin_id = _join(client, owner, "admin")
    owner_id = body["user"]["id"]
    # an admin cannot touch the owner role
    assert (
        client.patch(f"/v1/members/{owner_id}", json={"role": "viewer"}, headers=admin).status_code
        == 403
    )
    assert (
        client.patch(f"/v1/members/{admin_id}", json={"role": "owner"}, headers=admin).status_code
        == 403
    )
    # the only owner cannot step down or leave
    assert (
        client.patch(f"/v1/members/{owner_id}", json={"role": "admin"}, headers=owner).status_code
        == 409
    )
    assert client.delete(f"/v1/members/{owner_id}", headers=owner).status_code == 409
    assert (
        client.patch(
            f"/v1/members/{admin_id}", json={"role": "developer"}, headers=owner
        ).status_code
        == 204
    )
    roles = {
        m["user_id"]: m["role"] for m in client.get("/v1/members", headers=owner).json()["data"]
    }
    assert roles == {owner_id: "owner", admin_id: "developer"}
    assert client.delete(f"/v1/members/{admin_id}", headers=owner).status_code == 204
    assert client.get("/v1/apps", headers=admin).status_code == 403  # not a member any more


def test_an_invitation_works_once_and_only_for_its_email(client: TestClient) -> None:
    owner, _ = register_owner(client)
    invited = client.post(
        "/v1/members/invitations", json={"email": new_email(), "role": "viewer"}, headers=owner
    ).json()
    stranger = bearer(register_owner(client)[1]["session_token"])
    accept = {"token": invited["token"]}
    assert (
        client.post("/v1/members/invitations/accept", json=accept, headers=stranger).status_code
        == 404
    )
    listed = client.get("/v1/members/invitations", headers=owner).json()["data"]
    assert [i["id"] for i in listed] == [invited["id"]]
    assert (
        client.delete(f"/v1/members/invitations/{invited['id']}", headers=owner).status_code == 204
    )
    assert client.get("/v1/members/invitations", headers=owner).json()["data"] == []
    [row] = _sql("SELECT token_hash FROM invitations WHERE id = $1", invited["id"])
    assert row["token_hash"] == hashlib.sha256(invited["token"].encode()).digest()  # hash only


def test_an_invitation_is_refused_when_used_revoked_expired_or_already_a_member(
    client: TestClient, clock: MovableClock
) -> None:
    owner, body = register_owner(client)

    def invite(email: str) -> tuple[str, str]:
        invited = client.post(
            "/v1/members/invitations", json={"email": email, "role": "viewer"}, headers=owner
        )
        assert invited.status_code == 201, invited.text
        return str(invited.json()["token"]), str(invited.json()["id"])

    def accept(token: str, session: Headers) -> int:
        return client.post(
            "/v1/members/invitations/accept", json={"token": token}, headers=session
        ).status_code

    email = new_email()
    register(client, email, "Other")
    session = bearer(login(client, email)["session_token"])
    token, _ = invite(email)
    assert accept(token, session) == 200
    assert accept(token, session) == 404  # used

    revoked_email = new_email()
    register(client, revoked_email, "Other")
    revoked_session = bearer(login(client, revoked_email)["session_token"])
    token, invitation_id = invite(revoked_email)
    revoked = client.delete(f"/v1/members/invitations/{invitation_id}", headers=owner)
    assert revoked.status_code == 204
    assert accept(token, revoked_session) == 404

    token, _ = invite(body["user"]["email"])  # the owner is already a member
    assert accept(token, bearer(body["session_token"])) == 409

    late_email = new_email()
    register(client, late_email, "Other")
    token, _ = invite(late_email)
    clock.at += timedelta(days=8)  # INVITATION_LIFETIME is 7 days
    late_session = bearer(login(client, late_email)["session_token"])
    assert accept(token, late_session) == 404
