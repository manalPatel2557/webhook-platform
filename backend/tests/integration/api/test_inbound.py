"""FR-INB-01 to FR-INB-03: inbound webhook sources and unauthenticated ingestion."""

import base64
import hashlib
import hmac
import json
from datetime import timedelta

import asyncpg
import pytest
from fastapi.testclient import TestClient

from .conftest import MovableClock, register_owner
from .test_members import _join
from .test_metrics_and_rate_limits import _Limiter


def _sign_v1(secret_str: str, msg_id: str, ts: int, raw: bytes) -> dict[str, str]:
    key = base64.b64decode(secret_str.removeprefix("whsec_"))
    signed = f"{msg_id}.{ts}.".encode() + raw
    sig = "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return {
        "content-type": "application/json",
        "webhook-id": msg_id,
        "webhook-timestamp": str(ts),
        "webhook-signature": sig,
    }


def _create_app_and_source(
    client: TestClient,
    headers: dict[str, str],
    *,
    scheme: str = "standard_v1",
    header_name: str | None = None,
    encoding: str | None = None,
    secret: str | None = None,
) -> tuple[str, str, dict[str, object]]:
    app_id: str = client.post("/v1/apps", json={"name": "Inbound"}, headers=headers).json()["id"]
    assert (
        client.post("/v1/event-types", json={"name": "stripe.charge"}, headers=headers).status_code
        == 201
    )
    assert (
        client.post(
            f"/v1/apps/{app_id}/endpoints",
            json={"url": "https://hooks.example.com/inb", "filters": ["stripe.charge"]},
            headers=headers,
        ).status_code
        == 201
    )
    payload: dict[str, object] = {
        "name": "Stripe",
        "event_type": "stripe.charge",
        "scheme": scheme,
    }
    if header_name is not None:
        payload["header_name"] = header_name
    if encoding is not None:
        payload["encoding"] = encoding
    if secret is not None:
        payload["secret"] = secret
    created = client.post(f"/v1/apps/{app_id}/inbound-sources", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    return app_id, str(created.json()["id"]), created.json()


async def test_inbound_crud_signing_dedup_and_security_suite(
    client: TestClient, clock: MovableClock, owner: asyncpg.Connection
) -> None:
    headers, reg = register_owner(client)
    tenant_id = reg["tenant"]["id"]
    app_id, source_id, created = _create_app_and_source(client, headers)
    secret = str(created["secret"])
    assert secret.startswith("whsec_")
    assert created["ingest_url"] == f"/v1/in/{source_id}"

    # List and get never expose the secret.
    listed = client.get(f"/v1/apps/{app_id}/inbound-sources", headers=headers).json()
    assert len(listed["data"]) == 1
    assert "secret" not in listed["data"][0]
    fetched = client.get(f"/v1/apps/{app_id}/inbound-sources/{source_id}", headers=headers).json()
    assert "secret" not in fetched

    # Viewer cannot create inbound sources.
    viewer, _ = _join(client, headers, "viewer")
    assert (
        client.post(
            f"/v1/apps/{app_id}/inbound-sources",
            json={"name": "x", "event_type": "stripe.charge"},
            headers=viewer,
        ).status_code
        == 403
    )

    # FR-INB-01: non-JSON -> 415, oversized (300 KiB) -> 413, nothing stored.
    ts = int(clock.now().timestamp())
    raw = b'{"charge_id":"ch_1","amount":19.99}'
    assert (
        client.post(
            f"/v1/in/{source_id}",
            content=b"plain text",
            headers={"content-type": "text/plain"},
        ).status_code
        == 415
    )
    big = json.dumps({"pad": "x" * 300_000}).encode()
    assert (
        client.post(
            f"/v1/in/{source_id}",
            content=big,
            headers=_sign_v1(secret, "inb_big", ts, big),
        ).status_code
        == 413
    )

    # FR-INB-02: unsigned, wrong signature, stale (> 5 min) -> 401, nothing stored.
    assert (
        client.post(
            f"/v1/in/{source_id}", content=raw, headers={"content-type": "application/json"}
        ).status_code
        == 401
    )
    bad_sig = _sign_v1(secret, "inb_bad", ts, raw)
    bad_sig["webhook-signature"] = "v1,deadbeef"
    assert client.post(f"/v1/in/{source_id}", content=raw, headers=bad_sig).status_code == 401
    stale_ts = int((clock.now() - timedelta(minutes=6)).timestamp())
    assert (
        client.post(
            f"/v1/in/{source_id}",
            content=raw,
            headers=_sign_v1(secret, "inb_stale", stale_ts, raw),
        ).status_code
        == 401
    )
    msg_count = await owner.fetchval(
        "SELECT count(*) FROM messages WHERE tenant_id = $1", tenant_id
    )
    assert msg_count == 0

    # FR-INB-03: valid signed request -> 202, message + job created; retry deduplicates!
    ok_headers = _sign_v1(secret, "evt_101", ts, raw)
    accepted = client.post(f"/v1/in/{source_id}", content=raw, headers=ok_headers)
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["endpoints_matched"] == 1
    assert accepted.json()["event_type"] == "stripe.charge"

    replay = client.post(f"/v1/in/{source_id}", content=raw, headers=ok_headers)
    assert replay.status_code == 202
    assert replay.headers["idempotent-replayed"] == "true"
    assert replay.json()["id"] == accepted.json()["id"]

    # Same sender message ID with different body -> 409 conflict.
    other_raw = b'{"charge_id":"ch_2","amount":20.00}'
    conflict = client.post(
        f"/v1/in/{source_id}",
        content=other_raw,
        headers=_sign_v1(secret, "evt_101", ts, other_raw),
    )
    assert conflict.status_code == 409

    msg_total = await owner.fetchval(
        "SELECT count(*) FROM messages WHERE tenant_id = $1", tenant_id
    )
    assert msg_total == 1
    assert (
        await owner.fetchval("SELECT count(*) FROM delivery_jobs WHERE tenant_id = $1", tenant_id)
        == 1
    )

    # Disabling or deleting the source causes 404 on ingest.
    assert (
        client.patch(
            f"/v1/apps/{app_id}/inbound-sources/{source_id}",
            json={"enabled": False},
            headers=headers,
        ).status_code
        == 200
    )
    assert client.post(f"/v1/in/{source_id}", content=raw, headers=ok_headers).status_code == 404
    assert (
        client.delete(f"/v1/apps/{app_id}/inbound-sources/{source_id}", headers=headers).status_code
        == 204
    )


def test_inbound_hmac_sha256_and_per_source_rate_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, _ = register_owner(client)
    _app_id, source_id, _ = _create_app_and_source(
        client,
        headers,
        scheme="hmac_sha256",
        header_name="X-Hub-Signature-256",
        encoding="hex",
        secret="gh-secret",
    )
    raw = b'{"action":"opened"}'
    sig = "sha256=" + hmac.new(b"gh-secret", raw, hashlib.sha256).hexdigest()
    res = client.post(
        f"/v1/in/{source_id}",
        content=raw,
        headers={
            "content-type": "application/json",
            "X-Hub-Signature-256": sig,
            "X-GitHub-Delivery": "gh_1",
        },
    )
    assert res.status_code == 202, res.text
    # A replay with a swapped (unsigned) delivery ID is still the same message (T38).
    replay = client.post(
        f"/v1/in/{source_id}",
        content=raw,
        headers={
            "content-type": "application/json",
            "X-Hub-Signature-256": sig,
            "X-GitHub-Delivery": "gh_2",
        },
    )
    assert replay.status_code == 202
    assert replay.headers["idempotent-replayed"] == "true"
    assert replay.json()["id"] == res.json()["id"]

    # Per-source rate limit returns 429 with Retry-After.
    monkeypatch.setenv("WEBHOOK_RATE_INBOUND_PER_MIN", "1")
    client.app.state.limiter = _Limiter()  # type: ignore[attr-defined]
    assert (
        client.post(
            f"/v1/in/{source_id}",
            content=raw,
            headers={"content-type": "application/json", "X-Hub-Signature-256": sig},
        ).status_code
        == 202
    )
    limited = client.post(
        f"/v1/in/{source_id}",
        content=raw,
        headers={"content-type": "application/json", "X-Hub-Signature-256": sig},
    )
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "42"
