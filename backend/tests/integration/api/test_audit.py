"""The hash-chained audit log through the API (FR-OPS-01)."""

from fastapi.testclient import TestClient

from webhooks.domain.audit import GENESIS, AuditEvent, chain_hash

from .conftest import login, register_owner
from .test_messages import _sql


def test_audit_events_form_one_hash_chain_per_tenant(client: TestClient) -> None:
    owner, body = register_owner(client)
    tenant = body["tenant"]["id"]
    for name in ("a", "b"):
        client.post("/v1/api-keys", json={"name": name, "scopes": ["messages:read"]}, headers=owner)
    login(client, body["user"]["email"])
    client.post(
        "/v1/auth/login", json={"email": body["user"]["email"], "password": "wrong password!"}
    )
    rows = _sql(
        "SELECT tenant_id, occurred_at, actor_type, actor_id, action, target_type, target_id,"
        " request_id, prev_hash, hash FROM audit_events WHERE tenant_id = $1 ORDER BY id",
        tenant,
    )
    assert [r["action"] for r in rows][-2:] == ["user.login", "user.login_failed"]
    prev = GENESIS
    for r in rows:
        event = AuditEvent(
            r["tenant_id"],
            r["actor_type"],
            r["actor_id"],
            r["action"],
            r["target_type"],
            r["target_id"],
            r["request_id"],
        )
        assert bytes(r["prev_hash"]) == prev
        prev = chain_hash(prev, event, r["occurred_at"])
        assert bytes(r["hash"]) == prev
    [head] = _sql("SELECT last_hash FROM audit_chain_heads WHERE tenant_id = $1", tenant)
    assert bytes(head["last_hash"]) == prev

    page = client.get("/v1/audit-events?limit=2", headers=owner).json()
    assert len(page["data"]) == 2
    assert page["data"][0]["hash"] == prev.hex()
    older = client.get(f"/v1/audit-events?limit=50&before={page['next_before']}", headers=owner)
    assert len(older.json()["data"]) == len(rows) - 2
