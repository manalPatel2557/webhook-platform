"""Row-level security and the lookup functions (C.5.4, DB-04, DB-09, DB-10, DB-14).

Every tenant table gets the `tenant_isolation` policy, forced so not even the table owner
skips it by accident. The tenant comes from `app.tenant_id`, which `UnitOfWork.begin()` sets
with `set_config(..., true)` so it ends with the transaction.

The lookup functions answer the questions asked before a tenant is known. Each one is
SECURITY DEFINER owned by the NOLOGIN role `webhook_lookup`, pins `search_path`, uses only
schema-qualified tables and `$n` parameters, and is executable by exactly one caller role.
Bodies use `$1` rather than parameter names: in SQL functions a column with the same name
(`token_hash`) would win, and `WHERE token_hash = token_hash` matches every row.
`lookup_portal_link` arrives with the portal tables in V1.1.
"""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


RLS = [
    # format('%I') quotes each table name inside PostgreSQL; the list is fixed here
    """DO $$
    DECLARE t text;
    BEGIN
      FOREACH t IN ARRAY ARRAY['memberships', 'api_keys', 'applications', 'event_types',
          'endpoints', 'endpoint_filters', 'endpoint_secrets', 'messages',
          'idempotency_records', 'delivery_jobs', 'delivery_attempts', 'audit_events'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I'
          ' USING      (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), ''''))'
          ' WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), ''''))', t);
      END LOOP;
    END $$""",
    # DB-10: at login a user has no tenant yet, but may list their own memberships
    """CREATE POLICY own_memberships ON memberships FOR SELECT
      USING (user_id = NULLIF(current_setting('app.user_id', true), ''))""",
]

LOOKUP_ROLE = [  # column-level: exactly what the functions below read and write
    "GRANT USAGE ON SCHEMA public TO webhook_lookup",
    "GRANT SELECT (id, tenant_id, secret_hash, scopes, revoked_at) ON api_keys TO webhook_lookup",
    """GRANT SELECT (id, user_id, token_hash, expires_at, revoked_at), UPDATE (revoked_at), DELETE
      ON user_sessions TO webhook_lookup""",
    """GRANT SELECT (tenant_id, endpoint_id, status, next_attempt_at, lease_until, attempt_count)
      ON delivery_jobs TO webhook_lookup""",
    """GRANT SELECT (tenant_id, id, enabled, gate_not_before, breaker_open_until)
      ON endpoints TO webhook_lookup""",
]

FUNCTIONS = [
    # DB-09: authenticate an API key before its tenant is known; the hash is compared in Python
    """CREATE FUNCTION lookup.lookup_api_key(text)
      RETURNS TABLE (tenant_id text, secret_hash bytea, scopes text[], revoked_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT tenant_id, secret_hash, scopes, revoked_at FROM public.api_keys WHERE id = $1
      $$""",
    # DB-14: one session by the SHA-256 of its token, never a list
    """CREATE FUNCTION lookup.lookup_session(bytea)
      RETURNS TABLE (user_id text, expires_at timestamptz, revoked_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT user_id, expires_at, revoked_at FROM public.user_sessions WHERE token_hash = $1
      $$""",
    """CREATE FUNCTION lookup.revoke_session(bytea)
      RETURNS boolean
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        WITH revoked AS (
          UPDATE public.user_sessions SET revoked_at = now()
          WHERE token_hash = $1 AND revoked_at IS NULL
          RETURNING 1)
        SELECT count(*) > 0 FROM revoked
      $$""",
    # One batch of sessions expired for over a day; the worker calls it until it returns 0
    """CREATE FUNCTION lookup.purge_sessions()
      RETURNS integer
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        WITH purged AS (
          DELETE FROM public.user_sessions WHERE id IN (
            SELECT id FROM public.user_sessions
            WHERE expires_at < now() - interval '1 day' LIMIT 5000)
          RETURNING 1)
        SELECT count(*)::integer FROM purged
      $$""",
    # DB-04: tenants with claimable or settleable work, earliest first (C.5.4)
    """CREATE FUNCTION lookup.due_tenants(integer)
      RETURNS TABLE (tenant_id text, due_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT j.tenant_id, min(j.next_attempt_at) AS due_at
        FROM public.delivery_jobs j
        JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
        WHERE (    e.enabled
               AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
               AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())
               AND (   (j.status IN ('pending','retrying') AND j.next_attempt_at <= now())
                    OR (j.status = 'in_flight' AND j.lease_until < now()
                        AND j.attempt_count < 10)))
           OR (    j.status = 'in_flight' AND j.lease_until < now()
               AND (j.attempt_count >= 10 OR NOT e.enabled))
        GROUP BY j.tenant_id
        ORDER BY due_at
        LIMIT $1
      $$""",
]

# shortcut: a superuser owner may hand functions to a role without CREATE on the schema;
# once webhook_owner is a plain role (M7) it needs membership in webhook_lookup for this.
OWNERSHIP = [
    "ALTER FUNCTION lookup.lookup_api_key(text) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.lookup_session(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.revoke_session(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.purge_sessions() OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.due_tenants(integer) OWNER TO webhook_lookup",
]

EXECUTE = [  # one caller role each (C.5.4)
    "REVOKE ALL ON ALL FUNCTIONS IN SCHEMA lookup FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION lookup.lookup_api_key(text) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.lookup_session(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.revoke_session(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.purge_sessions() TO webhook_worker",
    "GRANT EXECUTE ON FUNCTION lookup.due_tenants(integer) TO webhook_worker",
]

STATEMENTS = RLS + LOOKUP_ROLE + FUNCTIONS + OWNERSHIP + EXECUTE
