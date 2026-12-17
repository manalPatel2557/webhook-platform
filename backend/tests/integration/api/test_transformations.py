"""Endpoint transformation API and storage tests (FR-TRN-01, FR-TRN-02, D6)."""

from fastapi.testclient import TestClient

from .conftest import register_owner
from .test_logs import shop_owner
from .test_messages import _sql

URL = "https://hooks.example.com/transformed"


def test_endpoint_rejects_invalid_or_oversized_transform_leaving_it_unchanged(
    client: TestClient,
) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]

    bad_op = client.post(
        f"/v1/apps/{app}/endpoints",
        json={"url": URL, "filters": ["*"], "transform": {"$eval": "1+1"}},
        headers=owner,
    )
    assert bad_op.status_code == 422

    too_big = client.post(
        f"/v1/apps/{app}/endpoints",
        json={"url": URL, "filters": ["*"], "transform": {"pad": "a" * 17_000}},
        headers=owner,
    )
    assert too_big.status_code == 422

    valid_tpl = {"order_id": {"$path": "order.id"}, "source": "v1"}
    created = client.post(
        f"/v1/apps/{app}/endpoints",
        json={"url": URL, "filters": ["*"], "transform": valid_tpl},
        headers=owner,
    )
    assert created.status_code == 201, created.text
    ep = created.json()
    assert ep["transform"] == valid_tpl

    bad_patch = client.patch(
        f"/v1/apps/{app}/endpoints/{ep['id']}",
        json={"transform": {"bad": {"$path": "a/b"}}},
        headers=owner,
    )
    assert bad_patch.status_code == 422
    fetched = client.get(f"/v1/apps/{app}/endpoints/{ep['id']}", headers=owner).json()
    assert fetched["transform"] == valid_tpl

    cleared = client.patch(
        f"/v1/apps/{app}/endpoints/{ep['id']}",
        json={"transform": None},
        headers=owner,
    )
    assert cleared.status_code == 200
    assert cleared.json()["transform"] is None


def test_ingestion_and_replay_store_transformed_bytes_and_dead_on_error(
    client: TestClient,
) -> None:
    owner = shop_owner(client)
    plain_ep = client.post(
        "/v1/apps/shop/endpoints", json={"url": URL, "filters": ["*"]}, headers=owner
    ).json()["id"]
    tr_ep = client.post(
        "/v1/apps/shop/endpoints",
        json={
            "url": URL,
            "filters": ["*"],
            "transform": {"order": {"$path": "order.id"}, "channel": "api"},
        },
        headers=owner,
    ).json()["id"]

    # Missing `$path`: message accepted, plain endpoint gets pending job, transformed gets dead job.
    bad_msg = client.post(
        "/v1/apps/shop/messages",
        json={"event_type": "invoice.paid", "data": {"other": 1}},
        headers=owner,
    )
    assert bad_msg.status_code == 202
    bad_id = bad_msg.json()["id"]
    rows = _sql(
        "SELECT endpoint_id, status, last_error_class, body FROM delivery_jobs"
        " WHERE message_id = $1 ORDER BY endpoint_id",
        bad_id,
    )
    by_ep = {r["endpoint_id"]: r for r in rows}
    assert by_ep[plain_ep]["status"] == "pending"
    assert by_ep[tr_ep]["status"] == "dead"
    assert by_ep[tr_ep]["last_error_class"] == "transform_error"
    assert by_ep[tr_ep]["body"] is None

    # Valid `$path`: transformed endpoint gets exact stored envelope bytes on ingestion and replay.
    ok_msg = client.post(
        "/v1/apps/shop/messages",
        json={"event_type": "invoice.paid", "data": {"order": {"id": "ord_9"}, "secret": "drop"}},
        headers=owner,
    )
    assert ok_msg.status_code == 202
    ok_id = ok_msg.json()["id"]
    [orig_job] = _sql(
        "SELECT status, body FROM delivery_jobs WHERE message_id = $1 AND endpoint_id = $2",
        ok_id,
        tr_ep,
    )
    assert orig_job["status"] == "pending"
    orig_body = bytes(orig_job["body"])
    assert b'"order":"ord_9"' in orig_body
    assert b'"channel":"api"' in orig_body
    assert b"drop" not in orig_body

    _sql(
        "UPDATE delivery_jobs SET status = 'dead', finished_at = now()"
        " WHERE message_id = $1 AND endpoint_id = $2",
        ok_id,
        tr_ep,
    )
    replayed = client.post(
        f"/v1/apps/shop/messages/{ok_id}/replay",
        json={"endpoint_id": tr_ep},
        headers=owner,
    )
    assert replayed.status_code == 202, replayed.text
    [rpl] = replayed.json()["data"]
    [rpl_job] = _sql("SELECT body FROM delivery_jobs WHERE id = $1", rpl["job_id"])
    assert bytes(rpl_job["body"]) == orig_body
