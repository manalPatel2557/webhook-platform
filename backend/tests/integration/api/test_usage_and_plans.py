"""FR-BIL-01 to FR-BIL-03: daily usage metering, plan limits (429 plan_limit), and GET /v1/usage."""

import csv
import io

import asyncpg
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass

from ..conftest import _url
from .conftest import register_owner
from .test_members import _join


def _setup_app_and_endpoint(client: TestClient, headers: dict[str, str]) -> tuple[str, str]:
    app_id: str = client.post("/v1/apps", json={"name": "Shop"}, headers=headers).json()["id"]
    assert (
        client.post("/v1/event-types", json={"name": "order.paid"}, headers=headers).status_code
        == 201
    )
    ep_id: str = client.post(
        f"/v1/apps/{app_id}/endpoints",
        json={"url": "https://hooks.example.com/h", "filters": ["order.paid"], "ordered": True},
        headers=headers,
    ).json()["id"]
    return app_id, ep_id


async def test_usage_meters_messages_attempts_and_bytes(
    client: TestClient, owner: asyncpg.Connection
) -> None:
    from ..db.conftest import OK, _worker

    headers, reg = register_owner(client)
    tenant_id = reg["tenant"]["id"]
    app_id, _ = _setup_app_and_endpoint(client, headers)

    for i in range(10):
        res = client.post(
            f"/v1/apps/{app_id}/messages",
            json={"event_type": "order.paid", "data": {"n": i}, "ordering_key": f"k{i}"},
            headers=headers,
        )
        assert res.status_code == 202, res.text

    await owner.execute("SELECT * FROM maintain_attempt_partitions(current_date, 1, 90)")
    engine = create_async_engine(_url("WORKER", "webhooks_test"))
    try:
        w = _worker(SqlUnitOfWork(engine))
        leases = await w.claim(tenant_id)
        assert len(leases) == 10
        body_size = leases[0].size
        # Fail 3 jobs once, then succeed all 10 (3 failed + 10 succeeded = 13 attempts).
        for lease in leases[:3]:
            s = await w.start(lease)
            assert s is not None
            assert await w.record(lease, s, Outcome(10, ErrorClass.HTTP, 503))
        await owner.execute(
            "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 second'"
            " WHERE tenant_id = $1 AND status = 'retrying'",
            tenant_id,
        )
        retried = await w.claim(tenant_id)
        assert len(retried) == 3
        for lease in [*leases[3:], *retried]:
            s = await w.start(lease)
            assert s is not None
            assert await w.record(lease, s, OK)
    finally:
        await engine.dispose()

    usage = client.get("/v1/usage", headers=headers)
    assert usage.status_code == 200, usage.text
    body = usage.json()
    assert body["totals"]["messages_accepted"] == 10
    assert body["totals"]["delivery_attempts"] == 13
    assert body["totals"]["bytes_delivered"] == 10 * body_size
    # 23 writes spread over up to 16 shard rows (migration 0020), summed back into one day.
    # All 23 on one shard has probability 16**-22.
    assert len(body["data"]) == 1
    assert (
        await owner.fetchval("SELECT count(*) FROM daily_usage WHERE tenant_id = $1", tenant_id) > 1
    )

    # CSV export returns the exact same day row.
    csv_res = client.get("/v1/usage?format=csv", headers=headers)
    assert csv_res.status_code == 200
    assert csv_res.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(csv_res.text)))
    assert rows[0] == ["date", "messages_accepted", "delivery_attempts", "bytes_delivered"]
    assert rows[1][1:] == ["10", "13", str(10 * body_size)]


async def test_plan_limits_block_overage_with_429_and_store_nothing(
    client: TestClient, owner: asyncpg.Connection
) -> None:
    headers, reg = register_owner(client)
    tenant_id = reg["tenant"]["id"]
    app_id, _ep = _setup_app_and_endpoint(client, headers)

    await owner.execute(
        "UPDATE tenants SET plan = 'starter', monthly_message_limit = 2,"
        " application_limit = 1, endpoint_limit = 1 WHERE id = $1",
        tenant_id,
    )
    tenant_info = client.get("/v1/tenant", headers=headers).json()
    assert tenant_info["plan"] == "starter"
    assert tenant_info["monthly_message_limit"] == 2

    # Application and endpoint limits return 429 plan_limit.
    app_over = client.post("/v1/apps", json={"name": "Second"}, headers=headers)
    assert app_over.status_code == 429
    assert app_over.json()["error"]["code"] == "plan_limit"

    ep_over = client.post(
        f"/v1/apps/{app_id}/endpoints",
        json={"url": "https://hooks.example.com/2", "filters": ["order.paid"]},
        headers=headers,
    )
    assert ep_over.status_code == 429
    assert ep_over.json()["error"]["code"] == "plan_limit"

    # Two messages accepted; third gets 429 plan_limit and stores nothing.
    first = client.post(
        f"/v1/apps/{app_id}/messages",
        json={"event_type": "order.paid", "data": {"n": 1}},
        headers={**headers, "Idempotency-Key": "msg-1"},
    )
    assert first.status_code == 202
    assert (
        client.post(
            f"/v1/apps/{app_id}/messages",
            json={"event_type": "order.paid", "data": {"n": 2}},
            headers=headers,
        ).status_code
        == 202
    )
    over = client.post(
        f"/v1/apps/{app_id}/messages",
        json={"event_type": "order.paid", "data": {"n": 3}},
        headers={**headers, "Idempotency-Key": "msg-3"},
    )
    assert over.status_code == 429
    assert over.json()["error"]["code"] == "plan_limit"

    # Idempotent replay of msg-1 still returns 202 even when at limit.
    replayed = client.post(
        f"/v1/apps/{app_id}/messages",
        json={"event_type": "order.paid", "data": {"n": 1}},
        headers={**headers, "Idempotency-Key": "msg-1"},
    )
    assert replayed.status_code == 202
    assert replayed.headers["idempotent-replayed"] == "true"

    # Nothing stored for the rejected 3rd message.
    msg_count = await owner.fetchval(
        "SELECT count(*) FROM messages WHERE tenant_id = $1", tenant_id
    )
    assert msg_count == 2
    assert (
        await owner.fetchval(
            "SELECT SUM(messages_accepted) FROM daily_usage WHERE tenant_id = $1", tenant_id
        )
        == 2
    )


def test_usage_route_requires_owner_or_admin(client: TestClient) -> None:
    owner_headers, _ = register_owner(client)

    viewer, _ = _join(client, owner_headers, "viewer")
    assert client.get("/v1/usage", headers=viewer).status_code == 403

    dev, _ = _join(client, owner_headers, "developer")
    assert client.get("/v1/usage", headers=dev).status_code == 403

    admin, _ = _join(client, owner_headers, "admin")
    assert client.get("/v1/usage", headers=admin).status_code == 200

    # Invalid date range returns 400.
    bad = client.get("/v1/usage?since=2026-12-10&until=2026-12-01", headers=owner_headers)
    assert bad.status_code == 400
