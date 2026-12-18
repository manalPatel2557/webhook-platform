"""Migration 0001 on real PostgreSQL: roles, grants and constraints (C.5.9, DB-16, NFR-SEC-03)."""

import asyncpg
import pytest
from asyncpg.exceptions import (
    CheckViolationError,
    ForeignKeyViolationError,
    InsufficientPrivilegeError,
)

from webhooks.core.ids import new_id

from ..conftest import Seed, tenant

_DENIED = pytest.raises(InsufficientPrivilegeError)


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


async def test_owner_is_a_plain_role_that_owns_the_schema(
    owner: asyncpg.Connection, plain_owner: asyncpg.Connection
) -> None:
    """ADR-0032: the bootstrap superuser owns nothing here and webhook_owner is not one."""
    assert await plain_owner.fetchval("SELECT current_user") == "webhook_owner"
    row = await owner.fetchrow(
        "SELECT rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolreplication, rolcreatedb"
        " FROM pg_roles WHERE rolname = 'webhook_owner'"
    )
    assert row is not None
    assert tuple(row.values()) == (True, False, False, False, False, True)
    foreign = await owner.fetch(
        "SELECT c.relname AS name, pg_get_userbyid(c.relowner) AS held_by FROM pg_class c"
        " WHERE c.relnamespace = 'public'::regnamespace AND c.relowner <> 'webhook_owner'::regrole"
        " UNION ALL SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace"
        " WHERE nspname = 'lookup' AND nspowner <> 'webhook_owner'::regrole"
        " UNION ALL SELECT datname, pg_get_userbyid(datdba) FROM pg_database"
        " WHERE datname = current_database() AND datdba <> 'webhook_owner'::regrole"
        " UNION ALL SELECT proname, pg_get_userbyid(proowner) FROM pg_proc"
        " WHERE pronamespace = 'lookup'::regnamespace AND proowner <> 'webhook_lookup'::regrole"
    )
    assert foreign == []


async def test_only_the_owner_role_creates_in_the_lookup_schema(owner: asyncpg.Connection) -> None:
    """0001 lends webhook_lookup CREATE while migrations run; 0019 takes it back (C.5.4)."""
    can_create = await owner.fetch(
        "SELECT rolname FROM pg_roles WHERE rolname LIKE 'webhook%' AND NOT rolsuper"
        " AND has_schema_privilege(oid, 'lookup', 'CREATE')"
    )
    assert [r["rolname"] for r in can_create] == ["webhook_owner"]


async def test_rls_binds_the_owner_too(plain_owner: asyncpg.Connection, seed: Seed) -> None:
    assert await plain_owner.fetch("SELECT id FROM endpoints") == []
    async with tenant(plain_owner, seed.tenant):
        rows = await plain_owner.fetch("SELECT id FROM endpoints")
    assert [r["id"] for r in rows] == [seed.endpoint]


@pytest.mark.parametrize(
    "statement",
    [
        "SET ROLE webhook_bootstrap",
        "SET ROLE webhook_owner",
        "SET ROLE webhook_lookup",
        "SET ROLE webhook_backup",
        "ALTER ROLE CURRENT_USER SUPERUSER",
        "ALTER ROLE CURRENT_USER BYPASSRLS",
        "CREATE ROLE sneaky",
        "CREATE DATABASE sneaky",
        "ALTER SYSTEM SET log_statement = 'all'",
        "COPY (SELECT 1) TO PROGRAM 'true'",
        "SELECT pg_read_file('postgresql.conf')",
        "SELECT rolpassword FROM pg_authid",
        "SET session_replication_role = replica",
    ],
)
async def test_runtime_roles_cannot_act_as_a_superuser(
    app: asyncpg.Connection, worker: asyncpg.Connection, statement: str
) -> None:
    for conn in (app, worker):
        with _DENIED:
            await conn.execute(statement)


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
    async with tenant(app, seed.tenant):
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
    async with tenant(worker, seed.tenant):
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
            "INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id,"
            " attempt_number, fencing_token, worker_id, started_at)"
            " VALUES ($1, $2, $3, $4, 1, 1, 'w1', '2000-01-01 00:00+00')",
            seed.tenant,
            new_id("att"),
            job,
            seed.endpoint,
        )
