"""Migration 0001 on real PostgreSQL: roles, grants and constraints (C.5.9, DB-16, NFR-SEC-03)."""

from dataclasses import dataclass

import asyncpg
import pytest
from asyncpg.exceptions import (
    CheckViolationError,
    ForeignKeyViolationError,
    InsufficientPrivilegeError,
)

from webhooks.core.ids import new_id

_DENIED = pytest.raises(InsufficientPrivilegeError)


@dataclass
class Seed:
    tenant: str
    other_tenant: str
    application: str
    endpoint: str
    other_endpoint: str  # belongs to other_tenant
    message: str
    user: str


@pytest.fixture
async def seed(owner: asyncpg.Connection) -> Seed:
    s = Seed(
        new_id("ten"),
        new_id("ten"),
        new_id("app"),
        new_id("ep"),
        new_id("ep"),
        new_id("msg"),
        new_id("usr"),
    )
    other_app = new_id("app")
    await owner.execute(
        "INSERT INTO tenants (id, name) VALUES ($1, 'A'), ($2, 'B')", s.tenant, s.other_tenant
    )
    await owner.execute(
        "INSERT INTO applications (tenant_id, id, name) VALUES ($1, $2, 'a'), ($3, $4, 'b')",
        s.tenant,
        s.application,
        s.other_tenant,
        other_app,
    )
    await owner.execute(
        "INSERT INTO endpoints (tenant_id, id, application_id, url) VALUES"
        " ($1, $2, $3, 'https://a.example'), ($4, $5, $6, 'https://b.example')",
        s.tenant,
        s.endpoint,
        s.application,
        s.other_tenant,
        s.other_endpoint,
        other_app,
    )
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
        " body_size) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
        s.tenant,
        s.message,
        s.application,
    )
    await owner.execute(
        "INSERT INTO users (id, email, password_hash) VALUES ($1, $2, 'x')",
        s.user,
        f"{s.user.lower()}@example.com",
    )
    return s


# ------------------------------------------------------------------ roles (NFR-SEC-03)


async def test_app_roles_cannot_bypass_rls_or_own_anything(owner: asyncpg.Connection) -> None:
    rows = await owner.fetch(
        "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles"
        " WHERE rolname IN ('webhook_app', 'webhook_worker')"
    )
    assert len(rows) == 2
    assert all(not any(row.values()) for row in rows)
    owned = await owner.fetchval(
        "SELECT count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner"
        " WHERE r.rolname IN ('webhook_app', 'webhook_worker')"
    )
    assert owned == 0


async def test_lookup_role_cannot_log_in(owner: asyncpg.Connection) -> None:
    row = await owner.fetchrow(
        "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'webhook_lookup'"
    )
    assert row is not None
    assert (row["rolcanlogin"], row["rolbypassrls"]) == (False, True)


@pytest.mark.parametrize(
    "ddl",
    [
        "CREATE TABLE public.sneaky (a int)",
        "CREATE TABLE lookup.sneaky (a int)",
        "ALTER TABLE endpoints ADD COLUMN sneaky int",
        "DROP TABLE messages",
        # DB-19: only the owner creates partitions
        "CREATE TABLE delivery_attempts_x PARTITION OF delivery_attempts"
        " FOR VALUES FROM ('2026-01-01') TO ('2026-01-02')",
    ],
)
async def test_app_roles_cannot_change_the_schema(
    app: asyncpg.Connection, worker: asyncpg.Connection, ddl: str
) -> None:
    for conn in (app, worker):
        with _DENIED:
            await conn.execute(ddl)


# ------------------------------------------------------------------ API role (DB-16)


async def test_app_never_reads_api_key_hashes(app: asyncpg.Connection) -> None:
    await app.fetch("SELECT id, scopes, revoked_at FROM api_keys")
    with _DENIED:
        await app.fetch("SELECT secret_hash FROM api_keys")


async def test_app_writes_sessions_but_cannot_read_them(
    app: asyncpg.Connection, seed: Seed
) -> None:
    await app.execute(
        "INSERT INTO user_sessions (user_id, token_hash, expires_at)"
        " VALUES ($1, $2, now() + interval '1 hour')",
        seed.user,
        b"\x01" * 32,
    )
    with _DENIED:
        await app.fetch("SELECT token_hash FROM user_sessions")


async def test_app_appends_audit_events_only(app: asyncpg.Connection, seed: Seed) -> None:
    await app.execute(
        "INSERT INTO audit_events (tenant_id, actor_type, action)"
        " VALUES ($1, 'system', 'test.event')",
        seed.tenant,
    )
    with _DENIED:
        await app.execute("UPDATE audit_events SET action = 'x'")
    with _DENIED:
        await app.execute("DELETE FROM audit_events")


# ------------------------------------------------------------------ worker role (DB-16)


async def test_worker_updates_operational_endpoint_columns(
    worker: asyncpg.Connection, seed: Seed
) -> None:
    done = await worker.execute(
        "UPDATE endpoints SET gate_not_before = now(), last_claimed_at = now() WHERE id = $1",
        seed.endpoint,
    )
    assert done == "UPDATE 1"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE endpoints SET url = 'https://evil.example'",
        "UPDATE endpoints SET application_id = 'app_x'",
        "UPDATE endpoint_filters SET pattern = '*'",
        "INSERT INTO endpoint_filters (tenant_id, endpoint_id, pattern) VALUES ('t', 'e', '*')",
        "UPDATE endpoint_secrets SET ciphertext = '\\x00'",
        "SELECT name FROM tenants",
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)"
        " VALUES ('t', 'm', 'a', 'e', '\\x00', 1)",
    ],
)
async def test_worker_cannot_change_urls_filters_secrets_or_messages(
    worker: asyncpg.Connection, statement: str
) -> None:
    with _DENIED:
        await worker.execute(statement)


# ------------------------------------------------------------------ constraints (C.5.9)


async def test_body_size_must_match_body(owner: asyncpg.Connection, seed: Seed) -> None:
    with pytest.raises(CheckViolationError):
        await owner.execute(
            "INSERT INTO messages (tenant_id, id, application_id, event_type,"
            " body, body_size) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 3)",
            seed.tenant,
            new_id("msg"),
            seed.application,
        )


async def test_lease_owner_needs_lease_expiry(owner: asyncpg.Connection, seed: Seed) -> None:
    with pytest.raises(CheckViolationError):
        await owner.execute(
            "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id,"
            " status, lease_owner) VALUES ($1, $2, $3, $4, 'in_flight', 'w1')",
            seed.tenant,
            new_id("job"),
            seed.message,
            seed.endpoint,
        )


async def test_job_cannot_point_at_another_tenants_endpoint(
    owner: asyncpg.Connection, seed: Seed
) -> None:
    with pytest.raises(ForeignKeyViolationError):
        await owner.execute(
            "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id,"
            " status) VALUES ($1, $2, $3, $4, 'pending')",
            seed.tenant,
            new_id("job"),
            seed.message,
            seed.other_endpoint,
        )


async def test_attempt_outside_every_partition_fails(owner: asyncpg.Connection, seed: Seed) -> None:
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id,"
        " status) VALUES ($1, $2, $3, $4, 'pending')",
        seed.tenant,
        job,
        seed.message,
        seed.endpoint,
    )
    with pytest.raises(CheckViolationError, match="no partition"):  # DB-19: no default partition
        await owner.execute(
            "INSERT INTO delivery_attempts (tenant_id, id, job_id,"
            " attempt_number, fencing_token, worker_id, started_at)"
            " VALUES ($1, $2, $3, 1, 1, 'w1', now())",
            seed.tenant,
            new_id("att"),
            job,
        )
