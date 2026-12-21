"""The worker loop end to end: PostgreSQL, the real pinned transport and the chaos receiver
(C.5.9, C.6.4; FR-DEL-01, FR-DEL-05, FR-DEL-14, NFR-REL-02, NFR-REL-04).

The URL check is faked to answer 127.0.0.1, because the real one rightly refuses it.
"""

import asyncio
from types import ModuleType
from typing import Any

import asyncpg
import pytest

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import format_secret
from webhooks.worker import dispatcher

from .conftest import (
    SECRET,
    Shop,
    _attempts,
    _dispatcher,
    _is,
    _job_to,
    _status,
    _true,
    _until,
    running,
)

pytestmark = pytest.mark.usefixtures("only_our_jobs")


async def test_delivers_a_signed_webhook(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHAOS_SECRET", format_secret(SECRET))
    job = await _job_to(owner, shop, chaos[1], "/ok?shop=1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _is(owner, job, "succeeded"))
    [request] = received
    assert (request["path"], request["webhook_id"], request["body"]) == (
        "/ok?shop=1",
        shop.message,
        "{}",
    )
    assert request["host"] == f"127.0.0.1:{chaos[1]}"
    assert request["signature_valid"] is True
    # CR-09: the attempt carries its job's endpoint, which route 31 lists by
    [attempt] = await _attempts(owner, job)
    endpoint = await owner.fetchval("SELECT endpoint_id FROM delivery_jobs WHERE id = $1", job)
    assert attempt["endpoint_id"] == endpoint
    assert attempt["response_headers_safe"] == '{"content-length":"0"}'


async def test_no_transaction_is_open_while_the_receiver_is_slow(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """FR-DEL-14 with a 2 s hold instead of 15 s: the property, not the duration, is tested."""
    job = await _job_to(owner, shop, chaos[1], "/slow/2")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
        await asyncio.sleep(0.2)
        # a transaction held across the request would be >= 0.2 s old; the loop's own short
        # polling transactions may be caught in flight and are not what FR-DEL-14 forbids
        open_transactions = await owner.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'webhook_worker'"
            " AND xact_start < clock_timestamp() - interval '150 ms'"
        )
        assert open_transactions == 0
        assert await _status(owner, job) == "in_flight"
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_the_lease_is_renewed_while_the_request_runs(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    job = await _job_to(owner, shop, chaos[1], "/slow/1.5")
    lease = "SELECT lease_until FROM delivery_jobs WHERE id = $1"
    async with running(_dispatcher(uow, renew_every=0.5)):
        await _until(lambda: _true(bool(received)))
        first = await owner.fetchval(lease, job)
        await asyncio.sleep(0.8)
        assert await owner.fetchval(lease, job) > first
        await _until(lambda: _is(owner, job, "succeeded"))


async def test_stop_lets_the_send_in_flight_finish(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """NFR-REL-04: after SIGTERM nothing new is claimed and the send in flight is recorded."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "succeeded"


async def test_a_killed_worker_job_is_taken_over_with_the_same_webhook_id(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
) -> None:
    """C.6.4 "worker killed during the request", NFR-REL-02 and NFR-REL-05: a grace of 0 s
    cancels the send mid-request, as a crash would; its lease then runs out."""
    job = await _job_to(owner, shop, chaos[1], "/slow/1")
    async with running(_dispatcher(uow, "dying", grace=0)):
        await _until(lambda: _true(bool(received)))
    assert await _status(owner, job) == "in_flight"
    await owner.execute(
        "UPDATE delivery_jobs SET lease_until = now() - interval '1 s' WHERE id = $1", job
    )
    async with running(_dispatcher(uow, "rescuer")):
        await _until(lambda: _is(owner, job, "succeeded"))
    first, second = await _attempts(owner, job)
    assert (first["error_class"], first["worker_id"]) == ("lease_expired", "dying")
    assert (second["status_code"], second["worker_id"]) == (200, "rescuer")
    assert [r["webhook_id"] for r in received] == [shop.message, shop.message]


async def test_a_tenant_at_its_endpoint_cap_is_not_skipped(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
    chaos: tuple[ModuleType, int],
    received: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-08 (C.7.8): 15 jobs to one endpoint, 10 in flight at a time. The 11th is claimed
    when a send finishes, not after the idle-tenant pause (set to 30 s here to make it show)."""
    monkeypatch.setattr(dispatcher, "SKIP", 30.0)
    job = await _job_to(owner, shop, chaos[1], "/slow/0.5")
    endpoint = await owner.fetchval("SELECT endpoint_id FROM delivery_jobs WHERE id = $1", job)
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " SELECT $1, id, $2, $3, 'pending' FROM unnest($4::text[]) AS id",
        shop.tenant,
        shop.message,
        endpoint,
        [new_id("job") for _ in range(14)],
    )
    succeeded = "SELECT count(*) FROM delivery_jobs WHERE endpoint_id = $1 AND status = 'succeeded'"
    async with running(_dispatcher(uow)):
        await _until(lambda: _true(len(received) >= 10))
        await _until(lambda: _count_is(owner, succeeded, endpoint, 15), seconds=5)


async def _count_is(owner: asyncpg.Connection, sql: str, arg: str, count: int) -> bool:
    return bool(await owner.fetchval(sql, arg) == count)


async def test_unloaded_master_key_retries_and_dead_letters_without_sending(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    from webhooks.domain.secrets import context
    from webhooks.security.encryption import EnvelopeCipher
    from webhooks.security.key_provider.local import LocalKeyProvider

    from .conftest import FakeTransport, _endpoint, _worker

    other_cipher = EnvelopeCipher(LocalKeyProvider(bytes(range(1, 33))))
    endpoint = await _endpoint(owner, shop, 1)
    sealed = await other_cipher.seal(SECRET, context(shop.tenant, endpoint, 1))
    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
        " nonce, wrapped_data_key, data_key_id, valid_from)"
        " VALUES ($1, $2, 1, 'v1', $3, $4, $5, $6, now() - interval '1 min')",
        shop.tenant,
        endpoint,
        sealed.ciphertext,
        sealed.nonce,
        sealed.wrapped_data_key,
        sealed.data_key_id,
    )
    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [job_id] = [
        r["id"]
        for r in await owner.fetch("SELECT id FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
    ]
    # 10 attempts fail with key_unavailable, never sending, and dead-letter on attempt 10.
    for n in range(1, 11):
        [lease] = await w.claim(shop.tenant)
        assert await w.deliver(lease) is True
        if n < 10:
            await owner.execute(
                "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 s' WHERE id = $1",
                job_id,
            )
    assert transport.sent == []
    assert await _status(owner, job_id) == "dead"
    attempts = await _attempts(owner, job_id)
    assert len(attempts) == 10
    assert all(a["error_class"] == "key_unavailable" for a in attempts)


@pytest.mark.parametrize("damage", ["flipped_secret_byte", "headers_not_json"])
async def test_unopenable_sealed_value_records_one_attempt_and_dead_letters(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop, damage: str
) -> None:
    """P1-02 (CR-28 B2): a damaged sealed value is a classified failure, not a crash that
    leaves the job in_flight to be reclaimed forever. One attempt, dead at once, nothing sent."""
    from webhooks.domain.secrets import context, headers_context

    from .conftest import CIPHER, FakeTransport, _endpoint, _worker

    endpoint = await _endpoint(owner, shop, 1)
    sealed = await CIPHER.seal(SECRET, context(shop.tenant, endpoint, 1))
    ciphertext = sealed.ciphertext
    if damage == "flipped_secret_byte":
        ciphertext = bytes([ciphertext[0] ^ 1]) + ciphertext[1:]
    else:
        headers = await CIPHER.seal(b"not json", headers_context(shop.tenant, endpoint))
        await owner.execute(
            "UPDATE endpoints SET headers_ciphertext = $2, headers_nonce = $3,"
            " headers_wrapped_key = $4, headers_key_id = $5 WHERE id = $1",
            endpoint,
            headers.ciphertext,
            headers.nonce,
            headers.wrapped_data_key,
            headers.data_key_id,
        )
    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
        " nonce, wrapped_data_key, data_key_id, valid_from)"
        " VALUES ($1, $2, 1, 'v1', $3, $4, $5, $6, now() - interval '1 min')",
        shop.tenant,
        endpoint,
        ciphertext,
        sealed.nonce,
        sealed.wrapped_data_key,
        sealed.data_key_id,
    )
    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [lease] = await w.claim(shop.tenant)
    assert await w.deliver(lease) is True
    assert transport.sent == []
    assert await _status(owner, lease.job_id) == "dead"
    assert (
        await owner.fetchval("SELECT lease_owner FROM delivery_jobs WHERE id = $1", lease.job_id)
        is None
    )
    [attempt] = await _attempts(owner, lease.job_id)
    assert attempt["error_class"] == "unsealable"
    assert attempt["finished_at"] is not None
    assert await w.claim(shop.tenant) == []  # never reclaimed


async def test_rotated_v1_and_v2a_delivered_signatures(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    """P1 FR-SEC-02/03/07: rotation delivers two v1 signatures, expired drops to one, and v2a
    verifies against its whpk_ public key."""
    import base64
    import hashlib
    import hmac

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    from webhooks.domain.secrets import context
    from webhooks.security.signing import new_ed25519_key

    from .conftest import CIPHER, FakeTransport, _endpoint, _worker

    ep = await _endpoint(owner, shop, 3)
    jobs = [
        r["id"]
        for r in await owner.fetch(
            "SELECT id FROM delivery_jobs WHERE endpoint_id = $1 ORDER BY id", ep
        )
    ]
    sec1, sec2 = b"A" * 32, b"B" * 32
    s1 = await CIPHER.seal(sec1, context(shop.tenant, ep, 1))
    s2 = await CIPHER.seal(sec2, context(shop.tenant, ep, 2))
    seed3, pub3 = new_ed25519_key()
    s3 = await CIPHER.seal(seed3, context(shop.tenant, ep, 3))

    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
        " nonce, wrapped_data_key, data_key_id, valid_from, valid_until) VALUES"
        " ($1, $2, 1, 'v1', $3, $4, $5, $6, now() - interval '2 hours', now() + interval '1 hour'),"
        " ($1, $2, 2, 'v1', $7, $8, $9, $10, now() - interval '1 hour', NULL)",
        shop.tenant,
        ep,
        s1.ciphertext,
        s1.nonce,
        s1.wrapped_data_key,
        s1.data_key_id,
        s2.ciphertext,
        s2.nonce,
        s2.wrapped_data_key,
        s2.data_key_id,
    )
    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [lease1] = await w.claim(shop.tenant, per_endpoint_cap=1)
    assert await w.deliver(lease1)
    hdrs1 = transport.sent[-1][2]
    sigs1 = hdrs1["webhook-signature"].split()
    assert len(sigs1) == 2
    assert all(s.startswith("v1,") for s in sigs1)
    signed = f"{hdrs1['webhook-id']}.{hdrs1['webhook-timestamp']}.".encode() + transport.sent[-1][3]
    for tok, key in zip(sigs1, (sec1, sec2), strict=True):
        expected = "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        assert tok == expected

    # After valid_until passes, version 1 drops out and only version 2 signs.
    await owner.execute(
        "UPDATE endpoint_secrets SET valid_until = now() - interval '1 second'"
        " WHERE endpoint_id = $1 AND version = 1",
        ep,
    )
    [lease2] = await w.claim(shop.tenant, per_endpoint_cap=1)
    assert await w.deliver(lease2)
    sigs2 = transport.sent[-1][2]["webhook-signature"].split()
    assert len(sigs2) == 1
    assert sigs2[0].startswith("v1,")

    # Add v2a version 3 and expire version 2; verify delivered v2a signature with public key.
    await owner.execute(
        "UPDATE endpoint_secrets SET valid_until = now() - interval '1 second'"
        " WHERE endpoint_id = $1 AND version = 2",
        ep,
    )
    await owner.execute(
        "INSERT INTO endpoint_secrets (tenant_id, endpoint_id, version, scheme, ciphertext,"
        " public_key, nonce, wrapped_data_key, data_key_id, valid_from)"
        " VALUES ($1, $2, 3, 'v2a', $3, $4, $5, $6, $7, now() - interval '1 min')",
        shop.tenant,
        ep,
        s3.ciphertext,
        pub3,
        s3.nonce,
        s3.wrapped_data_key,
        s3.data_key_id,
    )
    [lease3] = await w.claim(shop.tenant, per_endpoint_cap=1)
    assert await w.deliver(lease3)
    hdrs3 = transport.sent[-1][2]
    sig3 = hdrs3["webhook-signature"]
    assert sig3.startswith("v2a,")
    digest = hashlib.sha256(
        f"{ep}.{hdrs3['webhook-id']}.{hdrs3['webhook-timestamp']}.".encode() + transport.sent[-1][3]
    ).digest()
    Ed25519PublicKey.from_public_bytes(pub3).verify(base64.b64decode(sig3[4:]), digest)
    assert len(jobs) == 3


async def test_transformed_job_body_is_signed_and_identical_on_retry_and_bulk_replay(
    uow: SqlUnitOfWork,
    owner: asyncpg.Connection,
    shop: Shop,
) -> None:
    import hashlib
    import hmac

    from webhooks.core.clock import SystemClock
    from webhooks.domain.delivery import Outcome
    from webhooks.domain.retry_classes import ErrorClass
    from webhooks.security.signing import signature_header
    from webhooks.services.chores import ChoreService
    from webhooks.services.delivery import DeliveryService

    from .conftest import CIPHER, SECRET, TABLE, FakeGuard, _signed_endpoint

    transformed = b'{"type":"order.paid","timestamp":"2026-06-01T00:00:00Z","data":{"id":"o1"}}'
    cipher = CIPHER
    ep = await _signed_endpoint(owner, shop, 0, "https://receiver.example/tr")
    await owner.execute(
        'UPDATE endpoints SET transform = \'{"id": {"$path": "id"}}\'::jsonb WHERE id = $1',
        ep,
    )
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
        " body, body_size)"
        " VALUES ($1, $2, $3, $4, 'pending', $5, $6)",
        shop.tenant,
        job,
        shop.message,
        ep,
        transformed,
        len(transformed),
    )

    class FlakyThenOk:
        def __init__(self) -> None:
            self.sent: list[tuple[dict[str, str], bytes]] = []
            self.calls = 0

        async def post(
            self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
        ) -> Outcome:
            self.sent.append((dict(headers), body))
            self.calls += 1
            if self.calls == 1:
                return Outcome(10, ErrorClass.HTTP, 503)
            return Outcome(10, status_code=200)

    transport = FlakyThenOk()
    w = DeliveryService(
        uow,
        "w-tr",
        TABLE,
        cipher=cipher,
        guard=FakeGuard(),
        transport=transport,
        sign=signature_header,
        clock=SystemClock(),
    )
    [lease1] = await w.claim(shop.tenant, per_endpoint_cap=1)
    assert await w.deliver(lease1) is True  # the 503 attempt is recorded
    await owner.execute("UPDATE delivery_jobs SET next_attempt_at = now() WHERE id = $1", job)
    [lease2] = await w.claim(shop.tenant, per_endpoint_cap=1)
    assert await w.deliver(lease2) is True

    # Retry signed identical transformed bytes (never re-transformed or falling back to m.body).
    for hdrs, body in transport.sent:
        assert body == transformed
        signed = f"{hdrs['webhook-id']}.{hdrs['webhook-timestamp']}.".encode() + body
        expected_sig = (
            "v1,"
            + __import__("base64")
            .b64encode(hmac.new(SECRET, signed, hashlib.sha256).digest())
            .decode()
        )
        assert expected_sig in hdrs["webhook-signature"].split()

    # Bulk replay also transforms stored message data for that endpoint.
    msg2 = new_id("msg")
    orig_env = b'{"type":"order.paid","timestamp":"2026-06-01T00:00:00Z","data":{"id":"o1","x":1}}'
    job2 = new_id("job")
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
        " VALUES ($1, $2, $3, 'order.paid', $4, $5)",
        shop.tenant,
        msg2,
        shop.app,
        orig_env,
        len(orig_env),
    )
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
        " finished_at, body, body_size)"
        " VALUES ($1, $2, $3, $4, 'dead', now(), $5, $6)",
        shop.tenant,
        job2,
        msg2,
        ep,
        transformed,
        len(transformed),
    )
    await owner.execute(
        "INSERT INTO replay_tasks (tenant_id, id, endpoint_id, since, statuses, created_by)"
        " VALUES ($1, $2, $3, '2020-01-01T00:00:00Z', ARRAY['dead'], 'usr_test')",
        shop.tenant,
        new_id("rpl"),
        ep,
    )
    await ChoreService(uow, None, cipher).run_once()
    rows = await owner.fetch(
        "SELECT id, status, body FROM delivery_jobs"
        " WHERE endpoint_id = $1 AND replay_of_job_id = $2",
        ep,
        job2,
    )
    assert len(rows) == 1
    assert rows[0]["status"] == "pending"
    assert b'"data":{"id":"o1"}' in bytes(rows[0]["body"])
    assert b'"x":1' not in bytes(rows[0]["body"])
