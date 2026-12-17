"""The customer portal end to end (FR-POR-01 to 03): single-use link, cookie session, scope."""

from http.cookies import SimpleCookie

from fastapi.testclient import TestClient

from .conftest import register_owner
from .test_messages import _sql

Headers = dict[str, str]
URL = "https://hooks.example.com/billing"


def _redeem(client: TestClient, owner: Headers, app: str) -> tuple[str, str]:
    link = client.post(f"/v1/apps/{app}/portal-links", headers=owner)
    assert link.status_code == 201, link.text
    token = link.json()["token"]
    redeemed = client.get(f"/portal/redeem?token={token}", follow_redirects=False)
    assert redeemed.status_code == 303
    assert "token" not in redeemed.headers["location"]
    assert redeemed.headers["referrer-policy"] == "no-referrer"
    jar: SimpleCookie = SimpleCookie()
    for header in redeemed.headers.get_list("set-cookie"):
        jar.load(header)
    session = jar["wh_portal"]
    assert session["httponly"]
    assert session["secure"]
    assert session["samesite"] == "strict"
    # single use
    again = client.get(f"/portal/redeem?token={token}", follow_redirects=False)
    assert again.status_code == 401
    return session.value, jar["wh_portal_csrf"].value


def test_portal_session_is_scoped_to_one_application(client: TestClient) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]
    other = client.post("/v1/apps", json={"name": "Other"}, headers=owner).json()["id"]
    cookie, csrf = _redeem(client, owner, app)
    portal = {"Cookie": f"wh_portal={cookie}"}

    assert client.get("/v1/portal/session", headers=portal).json()["application_id"] == app
    assert client.get(f"/v1/apps/{app}/endpoints", headers=portal).status_code == 200
    assert client.get(f"/v1/apps/{other}/endpoints", headers=portal).status_code == 403
    assert client.get("/v1/apps", headers=portal).status_code in (401, 403)  # no app in path
    body = {"url": URL, "filters": ["*"]}
    assert client.post(f"/v1/apps/{app}/endpoints", json=body, headers=portal).status_code == 403
    made = client.post(
        f"/v1/apps/{app}/endpoints", json=body, headers={**portal, "X-CSRF-Token": csrf}
    )
    assert made.status_code == 201, made.text
    # sending messages is not the customer's to do
    send = client.post(
        f"/v1/apps/{app}/messages",
        json={"event_type": "a.b", "data": {}},
        headers={**portal, "X-CSRF-Token": csrf},
    )
    assert send.status_code == 403
    assert client.get("/v1/portal/notices", headers=portal).json() == {"data": []}

    assert client.delete(f"/v1/apps/{app}/portal-sessions", headers=owner).status_code == 204
    assert client.get(f"/v1/apps/{app}/endpoints", headers=portal).status_code == 401


def test_portal_session_cannot_leave_its_tenant_or_reach_tenant_admin(client: TestClient) -> None:
    owner, body = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]
    other_owner, other_body = register_owner(client)
    foreign = client.post("/v1/apps", json={"name": "Theirs"}, headers=other_owner).json()["id"]
    cookie, _ = _redeem(client, owner, app)
    portal = {"Cookie": f"wh_portal={cookie}"}

    # another tenant's application, with or without naming that tenant in the header
    assert client.get(f"/v1/apps/{foreign}/endpoints", headers=portal).status_code == 403
    spoofed = {**portal, "X-Tenant-Id": other_body["tenant"]["id"]}
    assert client.get(f"/v1/apps/{foreign}/endpoints", headers=spoofed).status_code == 403
    assert client.get(f"/v1/apps/{app}/endpoints", headers=spoofed).status_code == 200  # ignored
    # tenant administration is never the customer's
    for path in ("/v1/members", "/v1/audit-events", "/v1/api-keys", "/v1/tenant"):
        assert client.get(path, headers=portal).status_code in (401, 403), path

    # an expired session is refused (the database clock decides)
    _sql(
        "UPDATE portal_sessions SET expires_at = now() - interval '1 second'"
        " WHERE tenant_id = $1 AND application_id = $2",
        body["tenant"]["id"],
        app,
    )
    assert client.get(f"/v1/apps/{app}/endpoints", headers=portal).status_code == 401
