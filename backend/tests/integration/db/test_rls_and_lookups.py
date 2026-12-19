"""Migration 0002 on real PostgreSQL: tenant isolation and lookup functions (C.5.9, DB-04,
DB-09, DB-10, DB-14, DR-01, NFR-SEC-03)."""

import asyncio
import hashlib
from datetime import timedelta

import asyncpg
import pytest
from asyncpg.exceptions import InsufficientPrivilegeError

from webhooks.core.ids import new_id

from ..conftest import Seed, _connect, tenant

_TENANT_TABLES = [
    "invitations",  # V1.1 (migration 0008)
    "audit_chain_heads",
    "replay_tasks",
    "portal_links",
    "portal_sessions",
    "notices",
    "memberships",
    "api_keys",
    "applications",
    "event_types",
    "endpoints",
    "endpoint_filters",
    "endpoint_secrets",
    "messages",
    "idempotency_records",
    "delivery_jobs",
    "delivery_attempts",
    "audit_events",
    "daily_usage",  # V2 S2 (migration 0013)
    "inbound_sources",  # V2 S3 (migration 0014)
    "archived_days",  # V2 S6 (migration 0018)
    "job_outbox",  # V2 S7 (migration 0019)
]
_USER_TABLES = [
    "passkey_credentials",  # FR-AUTH-02 (migration 0012)
    "passkey_challenges",
]

# how PostgreSQL prints the policy expression of migrations 0002 and 0008
_TENANT_CHECK = "(tenant_id = NULLIF(current_setting('app.tenant_id'::text, true), ''::text))"


async def _add_job(owner: asyncpg.Connection, tenant_id: str, message: str, endpoint: str) -> str:
    job = new_id("job")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " VALUES ($1, $2, $3, $4, 'pending')",
        tenant_id,
        job,
        message,
        endpoint,
    )
    return job


# ------------------------------------------------------------------ RLS (DR-01, NFR-SEC-03)


async def test_every_tenant_table_has_forced_rls(owner: asyncpg.Connection) -> None:
    rows = await owner.fetch(
        "SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity"
        " AND relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')"
    )
    assert sorted(r["relname"] for r in rows) == sorted(_TENANT_TABLES + _USER_TABLES)


async def test_any_table_with_tenant_id_has_forced_rls_and_a_policy(
    owner: asyncpg.Connection,
) -> None:
    # found from the catalog, not a list, so a future tenant table cannot skip RLS (NFR-SEC-03)
    rows = await owner.fetch(
        "SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid"
        " WHERE a.attname = 'tenant_id' AND NOT a.attisdropped AND NOT c.relispartition"
        " AND c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')"
        " AND NOT (c.relrowsecurity AND c.relforcerowsecurity"
        "  AND EXISTS (SELECT 1 FROM pg_policies p"
        "   WHERE p.schemaname = 'public' AND p.tablename = c.relname))"
    )
    assert [r["relname"] for r in rows] == []


async def test_every_tenant_policy_is_the_tenant_check_and_nothing_wider(
    owner: asyncpg.Connection,
) -> None:
    # Policies are permissive and OR together, so one extra policy would widen every table it
    # sits on. Each tenant table has exactly the tenant_isolation policy for all commands,
    # checking the same tenant on read and write; memberships adds only the DB-10 read.
    rows = await owner.fetch(
        "SELECT tablename, policyname, cmd, permissive, qual, with_check FROM pg_policies"
        " WHERE schemaname = 'public'"
    )
    found = sorted((r["tablename"], r["policyname"], r["cmd"]) for r in rows)
    expected = sorted(
        [(t, "tenant_isolation", "ALL") for t in _TENANT_TABLES]
        + [
            ("memberships", "own_memberships", "SELECT"),
            ("passkey_credentials", "own_passkeys", "ALL"),
            ("passkey_challenges", "passkey_challenge_isolation", "ALL"),
        ]
    )
    assert found == expected
    for r in rows:
        assert r["permissive"] == "PERMISSIVE"
        if r["policyname"] == "tenant_isolation":
            # exactly the migration's expression: an added "OR ..." would widen it
            assert r["qual"] == r["with_check"] == _TENANT_CHECK


async def test_app_roles_cannot_reach_attempt_partitions_directly(
    owner: asyncpg.Connection, plain_owner: asyncpg.Connection
) -> None:
    # parent policies do not apply to a partition queried by name, so roles get no grant on one
    await plain_owner.fetch("SELECT * FROM maintain_attempt_partitions(current_date, 1, 30)")
    rows = await owner.fetch(
        "SELECT c.relname, r.rolname FROM pg_class c CROSS JOIN pg_roles r"
        " WHERE c.relispartition AND c.relnamespace = 'public'::regnamespace"
        " AND r.rolname IN ('webhook_app', 'webhook_worker')"
        " AND has_table_privilege(r.oid, c.oid, 'SELECT, INSERT, UPDATE, DELETE')"
    )
    assert [(r["relname"], r["rolname"]) for r in rows] == []
    assert await owner.fetchval(
        "SELECT count(*) FROM pg_class WHERE relispartition"
        " AND relnamespace = 'public'::regnamespace"
    )


@pytest.mark.parametrize(
    "query",
    [
        "SELECT count(*) FROM applications",
        "SELECT count(*) FROM endpoints",
        "SELECT count(*) FROM messages",
    ],
)
async def test_no_tenant_context_sees_zero_rows(
    app: asyncpg.Connection, seed: Seed, query: str
) -> None:
    assert await app.fetchval(query) == 0


async def test_tenant_sees_only_its_own_rows(app: asyncpg.Connection, seed: Seed) -> None:
    async with tenant(app, seed.tenant):
        ids = await app.fetch("SELECT id FROM endpoints")
        assert [r["id"] for r in ids] == [seed.endpoint]
        assert (
            await app.fetchval("SELECT url FROM endpoints WHERE id = $1", seed.other_endpoint)
            is None
        )


async def test_tenant_cannot_update_another_tenants_rows(
    app: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    for conn in (app, worker):
        async with tenant(conn, seed.tenant):
            done = await conn.execute(
                "UPDATE endpoints SET enabled = false WHERE id = $1", seed.other_endpoint
            )
        assert done == "UPDATE 0"


async def test_tenant_cannot_insert_rows_for_another_tenant(
    app: asyncpg.Connection, seed: Seed
) -> None:
    with pytest.raises(InsufficientPrivilegeError, match="row-level security"):
        async with tenant(app, seed.tenant):
            await app.execute(
                "INSERT INTO applications (tenant_id, id, name) VALUES ($1, $2, 'x')",
                seed.other_tenant,
                new_id("app"),
            )


async def test_context_ends_with_the_transaction(app: asyncpg.Connection, seed: Seed) -> None:
    async with tenant(app, seed.tenant):
        assert await app.fetchval("SELECT count(*) FROM endpoints") == 1
    # same connection, as a pool would hand it out next
    assert await app.fetchval("SELECT current_setting('app.tenant_id', true)") in ("", None)
    assert await app.fetchval("SELECT count(*) FROM endpoints") == 0


async def test_app_cannot_switch_rls_off(app: asyncpg.Connection, seed: Seed) -> None:
    await app.execute("SET row_security = off")
    with pytest.raises(InsufficientPrivilegeError):
        await app.fetch("SELECT id FROM endpoints")


async def test_user_lists_own_memberships_before_choosing_a_tenant(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    await owner.execute(
        "INSERT INTO memberships (tenant_id, user_id, role) VALUES ($1, $3, 'owner'),"
        " ($2, $3, 'owner')",
        seed.tenant,
        seed.other_tenant,
        seed.user,
    )
    async with app.transaction():
        await app.execute("SELECT set_config('app.user_id', $1, true)", seed.user)
        rows = await app.fetch("SELECT tenant_id FROM memberships")
    assert sorted(r["tenant_id"] for r in rows) == sorted([seed.tenant, seed.other_tenant])


# ------------------------------------------------------------------ hardened functions


async def test_security_definer_functions_are_hardened(owner: asyncpg.Connection) -> None:
    rows = await owner.fetch(
        "SELECT p.oid::regprocedure::text AS name, p.proconfig, p.proowner::regrole::text AS owner,"
        " p.proacl IS NULL OR EXISTS (SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee = 0)"
        " AS public_can_execute"
        " FROM pg_proc p WHERE p.prosecdef"
    )
    assert len(rows) == 20  # 5 (0002), 9 (0008), 2 (0012), 1 each (0014, 0015, 0019, 0021)
    for row in rows:
        assert row["proconfig"] == ["search_path=pg_catalog, pg_temp"], row["name"]
        assert row["owner"] == "webhook_lookup", row["name"]
        assert row["public_can_execute"] is False, row["name"]


@pytest.mark.parametrize(
    ("call", "caller"),
    [
        ("SELECT * FROM lookup.lookup_api_key('key_x')", "app"),
        ("SELECT * FROM lookup.lookup_session('\\x00'::bytea)", "app"),
        ("SELECT lookup.revoke_session('\\x00'::bytea)", "app"),
        ("SELECT lookup.purge_sessions()", "worker"),
        ("SELECT * FROM lookup.due_tenants(1)", "worker"),
        ("SELECT * FROM lookup.lookup_invitation('\\x00'::bytea)", "app"),
        ("SELECT * FROM lookup.use_refresh_token('\\x00'::bytea)", "app"),
        ("SELECT lookup.revoke_family('\\x00'::bytea)", "app"),
        ("SELECT lookup.purge_refresh_tokens()", "worker"),
        ("SELECT * FROM lookup.redeem_portal_link('\\x00'::bytea)", "app"),
        ("SELECT * FROM lookup.lookup_portal_session('\\x00'::bytea)", "app"),
        ("SELECT * FROM lookup.notice_recipients('ten_x')", "worker"),
        ("SELECT * FROM lookup.chore_tenants()", "worker"),
        ("SELECT * FROM lookup.queue_stats()", "worker"),
        ("SELECT * FROM lookup.get_passkey('\\x00'::bytea)", "app"),
        ("SELECT lookup.use_passkey('\\x00'::bytea, 1)", "app"),
        ("SELECT * FROM lookup.lookup_inbound_source('inb_x')", "app"),
    ],
)
async def test_each_function_has_exactly_one_caller_role(
    app: asyncpg.Connection, worker: asyncpg.Connection, call: str, caller: str
) -> None:
    allowed, denied = (app, worker) if caller == "app" else (worker, app)
    await allowed.fetch(call)
    with pytest.raises(InsufficientPrivilegeError):
        await denied.fetch(call)


# ------------------------------------------------------------------ API keys (DB-09)


async def test_api_key_lookup_needs_no_tenant_context(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    key, secret_hash = new_id("key"), hashlib.sha256(b"secret").digest()
    await owner.execute(
        "INSERT INTO api_keys (tenant_id, id, name, secret_hash, scopes, created_by)"
        " VALUES ($1, $2, 'ci', $3, '{messages:write}', $4)",
        seed.tenant,
        key,
        secret_hash,
        seed.user,
    )
    row = await app.fetchrow("SELECT * FROM lookup.lookup_api_key($1)", key)
    assert row is not None
    assert (row["tenant_id"], row["secret_hash"], row["scopes"], row["revoked_at"]) == (
        seed.tenant,
        secret_hash,
        ["messages:write"],
        None,
    )
    assert await app.fetchrow("SELECT * FROM lookup.lookup_api_key($1)", new_id("key")) is None


# ------------------------------------------------------------------ sessions (DB-14)


async def _add_session(owner: asyncpg.Connection, user: str, expires: timedelta) -> bytes:
    token_hash = hashlib.sha256(new_id("usr").encode()).digest()
    await owner.execute(
        "INSERT INTO user_sessions (user_id, token_hash, expires_at) VALUES ($1, $2, now() + $3)",
        user,
        token_hash,
        expires,
    )
    return token_hash


# ------------------------------------------------------------------ refresh tokens (FR-AUTH-03)


async def _add_refresh(
    owner: asyncpg.Connection, user: str, family: str, expires: timedelta
) -> bytes:
    token_hash = hashlib.sha256(new_id("rt").encode()).digest()
    await owner.execute(
        "INSERT INTO refresh_tokens (user_id, family_id, token_hash, expires_at)"
        " VALUES ($1, $2, $3, now() + $4)",
        user,
        family,
        token_hash,
        expires,
    )
    return token_hash


async def test_expired_refresh_token_is_refused_without_revoking_its_family(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    family = new_id("fam")
    expired = await _add_refresh(owner, seed.user, family, timedelta(seconds=-1))
    live = await _add_refresh(owner, seed.user, family, timedelta(days=1))
    assert await app.fetch("SELECT * FROM lookup.use_refresh_token($1)", expired) == []
    # an expired token is not reuse: the rest of the family keeps working
    assert (
        await owner.fetchval("SELECT revoked_at FROM refresh_tokens WHERE token_hash = $1", live)
        is None
    )
    rows = await app.fetch("SELECT * FROM lookup.use_refresh_token($1)", live)
    assert [(r["family_id"], r["outcome"]) for r in rows] == [(family, "ok")]


async def test_two_refreshes_racing_on_one_token_give_one_ok_and_revoke_the_family(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    family = new_id("fam")
    token = await _add_refresh(owner, seed.user, family, timedelta(days=1))
    sibling = await _add_refresh(owner, seed.user, family, timedelta(days=1))
    other = await _connect("APP")
    try:
        async with app.transaction():  # the first caller holds the row lock (FOR UPDATE)
            first = await app.fetch("SELECT outcome FROM lookup.use_refresh_token($1)", token)
            second = asyncio.create_task(
                other.fetch("SELECT outcome FROM lookup.use_refresh_token($1)", token)
            )
            await asyncio.sleep(0.2)
            assert not second.done()  # blocked behind the lock, not reading a stale row
        assert [r["outcome"] for r in first] == ["ok"]
        assert [r["outcome"] for r in await second] == ["reused"]
    finally:
        await other.close()
    # reuse revokes the whole family, including a token nobody presented
    assert await owner.fetchval(
        "SELECT revoked_at IS NOT NULL FROM refresh_tokens WHERE token_hash = $1", sibling
    )


async def test_session_lookup_returns_only_the_given_token(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    mine = await _add_session(owner, seed.user, timedelta(hours=1))
    await _add_session(owner, seed.user, timedelta(hours=1))
    rows = await app.fetch("SELECT * FROM lookup.lookup_session($1)", mine)
    assert len(rows) == 1
    assert rows[0]["user_id"] == seed.user


async def test_logout_revokes_the_session_once(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    token_hash = await _add_session(owner, seed.user, timedelta(hours=1))
    assert await app.fetchval("SELECT lookup.revoke_session($1)", token_hash) is True
    assert await app.fetchval("SELECT lookup.revoke_session($1)", token_hash) is False
    row = await app.fetchrow("SELECT * FROM lookup.lookup_session($1)", token_hash)
    assert row is not None
    assert row["revoked_at"] is not None


async def test_purge_removes_only_sessions_expired_over_a_day(
    owner: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    old = await _add_session(owner, seed.user, timedelta(hours=-25))
    recent = await _add_session(owner, seed.user, timedelta(hours=-1))
    while await worker.fetchval("SELECT lookup.purge_sessions()"):
        pass
    remaining = await owner.fetch(
        "SELECT token_hash FROM user_sessions WHERE token_hash = ANY($1)", [old, recent]
    )
    assert [r["token_hash"] for r in remaining] == [recent]


# ------------------------------------------------------------------ due tenants (DB-04)


async def test_due_tenants_skips_work_behind_a_429_pause(
    owner: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    await _add_job(owner, seed.tenant, seed.message, seed.endpoint)

    async def due() -> set[str]:
        return {
            r["tenant_id"] for r in await worker.fetch("SELECT * FROM lookup.due_tenants(10000)")
        }

    assert seed.tenant in await due()
    await owner.execute(
        "UPDATE endpoints SET gate_not_before = now() + interval '2 minutes' WHERE id = $1",
        seed.endpoint,
    )
    assert seed.tenant not in await due()


async def test_due_tenants_looks_past_a_paused_endpoint(
    owner: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    """CR-11: the per-tenant probe skips the oldest jobs when their endpoint is paused and
    reports the earliest claimable one instead."""
    paused = await _add_job(owner, seed.tenant, seed.message, seed.endpoint)
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 hour' WHERE id = $1", paused
    )
    await owner.execute(
        "UPDATE endpoints SET gate_not_before = now() + interval '2 minutes' WHERE id = $1",
        seed.endpoint,
    )
    open_endpoint = new_id("ep")
    await owner.execute(
        "INSERT INTO endpoints (tenant_id, id, application_id, url)"
        " VALUES ($1, $2, $3, 'https://hooks.example.com/open')",
        seed.tenant,
        open_endpoint,
        seed.application,
    )
    ready = await _add_job(owner, seed.tenant, seed.message, open_endpoint)
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() - interval '1 minute' WHERE id = $1",
        ready,
    )
    rows = await worker.fetch("SELECT * FROM lookup.due_tenants(10000)")
    [due_at] = [r["due_at"] for r in rows if r["tenant_id"] == seed.tenant]
    expected = await owner.fetchval(
        "SELECT next_attempt_at FROM delivery_jobs WHERE id = $1", ready
    )
    assert due_at == expected


async def test_due_tenants_does_not_read_the_backlog_of_a_blocked_tenant(
    owner: asyncpg.Connection, seed: Seed
) -> None:
    """NFR-REL-03, CR-27: with every endpoint blocked, the backlog costs nothing to skip."""

    async def jobs_read() -> int:
        return int(
            await owner.fetchval(
                "SELECT seq_tup_read + coalesce(idx_tup_fetch, 0) FROM pg_stat_xact_user_tables"
                " WHERE relname = 'delivery_jobs'"
            )
        )

    async def call() -> tuple[set[str], int]:
        before = await jobs_read()
        rows = await owner.fetch("SELECT * FROM lookup.due_tenants(10000)")
        return {r["tenant_id"] for r in rows}, await jobs_read() - before

    transaction = owner.transaction()
    await transaction.start()
    try:
        # the jobs below are not in the planner's statistics yet
        await owner.execute("SET LOCAL enable_seqscan = off")
        await owner.execute(
            "UPDATE endpoints SET breaker_state = 'open',"
            " breaker_open_until = now() + interval '2 minutes' WHERE tenant_id = $1",
            seed.tenant,
        )
        _, without_backlog = await call()
        await owner.execute(
            "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
            " SELECT $1, job, $2, $3, 'pending' FROM unnest($4::text[]) AS job",
            seed.tenant,
            seed.message,
            seed.endpoint,
            [new_id("job") for _ in range(2000)],
        )
        tenants, with_backlog = await call()
        assert seed.tenant not in tenants
        assert with_backlog - without_backlog < 100
        await owner.execute(
            "UPDATE endpoints SET breaker_state = 'closed', breaker_open_until = NULL"
            " WHERE tenant_id = $1",
            seed.tenant,
        )
        tenants, _ = await call()
        assert seed.tenant in tenants  # the same jobs are found once the breaker closes
    finally:
        await transaction.rollback()


# ------------------------------------------------------------------ queue depth (NFR-SCAL-04)


async def test_the_autoscaler_role_sees_the_queue_depth_and_nothing_else(
    owner: asyncpg.Connection, app: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    """KEDA has no tenant: it counts through the function, and RLS still hides every row."""
    depth = "SELECT lookup.due_job_count(10000)"

    async def due() -> int:
        async with owner.transaction():
            await owner.execute("SET LOCAL ROLE webhook_scaler")
            return int(await owner.fetchval(depth))

    before = await due()
    job = await _add_job(owner, seed.tenant, seed.message, seed.endpoint)
    assert await due() == before + 1
    async with owner.transaction():
        await owner.execute("SET LOCAL ROLE webhook_scaler")
        assert await owner.fetchval("SELECT lookup.due_job_count(0)") == 0  # stops at its limit
    await owner.execute(
        "UPDATE delivery_jobs SET next_attempt_at = now() + interval '1 hour' WHERE id = $1", job
    )
    assert await due() == before
    await owner.execute("UPDATE delivery_jobs SET next_attempt_at = now() WHERE id = $1", job)
    await owner.execute(
        "UPDATE endpoints SET gate_not_before = now() + interval '2 minutes' WHERE id = $1",
        seed.endpoint,
    )
    assert await due() == before  # more workers would not help a paused endpoint

    for conn in (app, worker):
        with pytest.raises(InsufficientPrivilegeError):
            await conn.fetch(depth)
    for denied in ("SELECT 1 FROM delivery_jobs", "SELECT * FROM lookup.due_tenants(1)"):
        async with owner.transaction():
            await owner.execute("SET LOCAL ROLE webhook_scaler")
            with pytest.raises(InsufficientPrivilegeError):
                async with owner.transaction():  # a savepoint
                    await owner.fetch(denied)
    role = await owner.fetchrow(
        "SELECT rolcanlogin, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'webhook_scaler'"
    )
    assert role is not None
    assert tuple(role.values()) == (False, False, False)


async def test_passkey_tables_enforce_rls_and_direct_update_is_denied(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    other_user = new_id("usr")
    await owner.execute(
        "INSERT INTO users (id, email, password_hash) VALUES ($1, $2, 'h')",
        other_user,
        other_user.lower() + "@example.com",
    )
    await owner.execute(
        "INSERT INTO passkey_credentials (credential_id, user_id, public_key, sign_count)"
        " VALUES ($1, $2, $3, 1)",
        b"cred-other",
        other_user,
        b"pk-other",
    )
    async with app.transaction():
        await app.execute("SELECT set_config('app.user_id', $1, true)", seed.user)
        assert await app.fetch("SELECT credential_id FROM passkey_credentials") == []
    with pytest.raises(InsufficientPrivilegeError):
        await app.execute("UPDATE passkey_credentials SET sign_count = 99")

    # Login lookup still works without app.user_id via lookup functions.
    async with app.transaction():
        row = await app.fetchrow("SELECT * FROM lookup.get_passkey($1)", b"cred-other")
        assert row is not None
        assert row["user_id"] == other_user
        await app.execute("SELECT lookup.use_passkey($1, 2)", b"cred-other")
    assert (
        await owner.fetchval(
            "SELECT sign_count FROM passkey_credentials WHERE credential_id = $1", b"cred-other"
        )
        == 2
    )


async def test_app_cannot_read_inbound_source_ciphertext(app: asyncpg.Connection) -> None:
    with pytest.raises(InsufficientPrivilegeError):
        await app.fetch("SELECT ciphertext FROM inbound_sources")


async def test_audit_chain_heads_lookup_is_owner_only(
    owner: asyncpg.Connection, app: asyncpg.Connection, worker: asyncpg.Connection, seed: Seed
) -> None:
    await owner.execute(
        "INSERT INTO audit_chain_heads (tenant_id, last_hash) VALUES ($1, $2)"
        " ON CONFLICT (tenant_id) DO NOTHING",
        seed.tenant,
        b"\x11" * 32,
    )
    rows = await owner.fetch("SELECT * FROM lookup.audit_chain_heads()")
    assert any(r["tenant_id"] == seed.tenant for r in rows)
    for role in (app, worker):
        with pytest.raises(InsufficientPrivilegeError):
            await role.fetch("SELECT * FROM lookup.audit_chain_heads()")


async def test_v11_and_v2_tables_enforce_cross_tenant_isolation_and_refresh_grant(
    owner: asyncpg.Connection, app: asyncpg.Connection, seed: Seed
) -> None:
    """P1: real cross-tenant SELECT/UPDATE/INSERT checks on V1.1/V2 tables + refresh_tokens."""
    with pytest.raises(InsufficientPrivilegeError):
        await app.fetch("SELECT * FROM refresh_tokens")

    inv_other = new_id("inv")
    rpl_other = new_id("rpl")
    pl_other = new_id("pl")
    ps_other = new_id("ps")
    inb_other = new_id("inb")
    other_app = new_id("app")
    await owner.execute(
        "INSERT INTO applications (tenant_id, id, name) VALUES ($1, $2, 'OtherApp')",
        seed.other_tenant,
        other_app,
    )
    await owner.execute(
        "INSERT INTO event_types (tenant_id, name) VALUES ($1, 'other.evt')", seed.other_tenant
    )
    await owner.execute(
        "INSERT INTO invitations (tenant_id, id, email, role, token_hash, invited_by, expires_at)"
        " VALUES ($1, $2, 'o@x.io', 'viewer', $3, $4, now() + interval '1 day')",
        seed.other_tenant,
        inv_other,
        b"\x21" * 32,
        seed.user,
    )
    await owner.execute(
        "INSERT INTO replay_tasks (tenant_id, id, endpoint_id, since, statuses)"
        " VALUES ($1, $2, $3, now(), ARRAY['dead'])",
        seed.other_tenant,
        rpl_other,
        seed.other_endpoint,
    )
    await owner.execute(
        "INSERT INTO portal_links (tenant_id, id, application_id, token_hash, expires_at)"
        " VALUES ($1, $2, $3, $4, now() + interval '10 min')",
        seed.other_tenant,
        pl_other,
        other_app,
        b"\x22" * 32,
    )
    await owner.execute(
        "INSERT INTO portal_sessions (tenant_id, id, application_id, token_hash, csrf_hash,"
        " expires_at) VALUES ($1, $2, $3, $4, $5, now() + interval '1 hour')",
        seed.other_tenant,
        ps_other,
        other_app,
        b"\x23" * 32,
        b"\x24" * 32,
    )
    await owner.execute(
        "INSERT INTO notices (tenant_id, endpoint_id, dead_jobs) VALUES ($1, $2, 1)",
        seed.other_tenant,
        seed.other_endpoint,
    )
    await owner.execute(
        "INSERT INTO daily_usage (tenant_id, usage_date, messages_accepted)"
        " VALUES ($1, current_date, 7)",
        seed.other_tenant,
    )
    await owner.execute(
        "INSERT INTO inbound_sources (tenant_id, id, application_id, name, event_type, scheme,"
        " ciphertext, nonce, wrapped_data_key, data_key_id)"
        " VALUES ($1, $2, $3, 'S', 'other.evt', 'standard_v1', '\\x01', $4, '\\x01', 'k')",
        seed.other_tenant,
        inb_other,
        other_app,
        bytes(12),
    )

    async with tenant(app, seed.tenant):
        for tbl in (
            "invitations",
            "replay_tasks",
            "portal_links",
            "portal_sessions",
            "notices",
            "daily_usage",
            "inbound_sources",
        ):
            assert await app.fetchval(f"SELECT count(*) FROM {tbl}") == 0  # noqa: S608  fixed names
        assert (
            await app.execute("UPDATE replay_tasks SET status = 'failed' WHERE id = $1", rpl_other)
            == "UPDATE 0"
        )
        with pytest.raises(InsufficientPrivilegeError, match="row-level security"):
            await app.execute(
                "INSERT INTO daily_usage (tenant_id, usage_date, messages_accepted)"
                " VALUES ($1, current_date, 1)",
                seed.other_tenant,
            )
