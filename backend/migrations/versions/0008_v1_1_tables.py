"""V1.1 tables, policies, grants and lookup functions (C.5.3, C.5.4).

- `invitations` (FR-AUTH-04): a hashed, single-use, 7-day token per invited email and role.
- `refresh_tokens` and `user_sessions.family_id` (FR-AUTH-03): 15-minute access tokens and
  rotating refresh tokens; reusing a rotated refresh token revokes its whole family.
- `audit_chain_heads` (FR-OPS-01): one row per tenant, locked to append the next link.
- `replay_tasks` (FR-LOG-04): paged bulk replay, worked through by the worker with a cursor.
- `portal_links`, `portal_sessions` (FR-POR-01 to 03): hashed bearer capabilities.
- `notices` (FR-END-06): grouped, deduplicated email notices per endpoint.

Tenant tables get the forced `tenant_isolation` policy of migration 0002. Global questions
(an invitation, refresh or portal token before the tenant is known; whom to email) go through
SECURITY DEFINER functions owned by `webhook_lookup`, as in 0002.
"""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


TABLES = [
    """CREATE TABLE invitations (
      tenant_id    text NOT NULL REFERENCES tenants(id),
      id           text NOT NULL CHECK (id ~ '^inv_[0-9A-HJKMNP-TV-Z]{26}$'),
      email        text NOT NULL CHECK (email = lower(email) AND length(email) <= 254),
      role         text NOT NULL CHECK (role IN ('owner','admin','developer','viewer')),
      token_hash   bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
      invited_by   text NOT NULL REFERENCES users(id),
      created_at   timestamptz NOT NULL DEFAULT now(),
      expires_at   timestamptz NOT NULL,
      accepted_at  timestamptz,
      revoked_at   timestamptz,
      PRIMARY KEY (tenant_id, id)
    )""",
    "ALTER TABLE user_sessions ADD COLUMN family_id text",
    # portal actions are audited with the portal session as actor (FR-POR-03)
    """ALTER TABLE audit_events DROP CONSTRAINT audit_events_actor_type_check,
      ADD CONSTRAINT audit_events_actor_type_check
      CHECK (actor_type IN ('user','api_key','system','portal'))""",
    """CREATE TABLE refresh_tokens (                 -- global, read only through lookup functions
      id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      user_id     text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      family_id   text NOT NULL,
      token_hash  bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
      created_at  timestamptz NOT NULL DEFAULT now(),
      expires_at  timestamptz NOT NULL,
      used_at     timestamptz,
      revoked_at  timestamptz
    )""",
    "CREATE INDEX refresh_tokens_family ON refresh_tokens (family_id)",
    "CREATE INDEX user_sessions_family ON user_sessions (family_id)",
    """CREATE TABLE audit_chain_heads (
      tenant_id  text PRIMARY KEY REFERENCES tenants(id),
      last_hash  bytea NOT NULL CHECK (length(last_hash) = 32),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE replay_tasks (
      tenant_id      text NOT NULL REFERENCES tenants(id),
      id             text NOT NULL CHECK (id ~ '^rpl_[0-9A-HJKMNP-TV-Z]{26}$'),
      endpoint_id    text NOT NULL,
      since          timestamptz NOT NULL,
      statuses       text[] NOT NULL CHECK (cardinality(statuses) > 0
                       AND statuses <@ ARRAY['dead','cancelled']::text[]),
      status         text NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending','running','done','failed')),
      cursor_at      timestamptz,
      cursor_id      text,
      replayed       integer NOT NULL DEFAULT 0,
      created_by     text,
      created_at     timestamptz NOT NULL DEFAULT now(),
      updated_at     timestamptz NOT NULL DEFAULT now(),
      finished_at    timestamptz,
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
    )""",
    """CREATE INDEX replay_tasks_open ON replay_tasks (tenant_id)
      WHERE status IN ('pending','running')""",
    """CREATE TABLE portal_links (
      tenant_id       text NOT NULL REFERENCES tenants(id),
      id              text NOT NULL CHECK (id ~ '^pl_[0-9A-HJKMNP-TV-Z]{26}$'),
      application_id  text NOT NULL,
      token_hash      bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
      created_at      timestamptz NOT NULL DEFAULT now(),
      expires_at      timestamptz NOT NULL,
      redeemed_at     timestamptz,
      revoked_at      timestamptz,
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
        ON DELETE CASCADE
    )""",
    """CREATE TABLE portal_sessions (
      tenant_id       text NOT NULL REFERENCES tenants(id),
      id              text NOT NULL CHECK (id ~ '^ps_[0-9A-HJKMNP-TV-Z]{26}$'),
      application_id  text NOT NULL,
      token_hash      bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
      csrf_hash       bytea NOT NULL CHECK (length(csrf_hash) = 32),
      created_at      timestamptz NOT NULL DEFAULT now(),
      expires_at      timestamptz NOT NULL,
      revoked_at      timestamptz,
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
        ON DELETE CASCADE
    )""",
    """CREATE TABLE notices (
      tenant_id        text NOT NULL REFERENCES tenants(id),
      id               bigint GENERATED ALWAYS AS IDENTITY,
      endpoint_id      text NOT NULL,
      disabled         boolean NOT NULL DEFAULT false,     -- the endpoint was disabled
      dead_jobs        integer NOT NULL DEFAULT 0,          -- jobs dead-lettered
      first_at         timestamptz NOT NULL DEFAULT now(),
      last_at          timestamptz NOT NULL DEFAULT now(),
      next_attempt_at  timestamptz NOT NULL DEFAULT now(),
      attempts         integer NOT NULL DEFAULT 0,
      sent_at          timestamptz,
      failed_at        timestamptz,                         -- gave up after the last retry
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
    )""",
    # one open notice per endpoint: new events fold into it (dedup and grouping)
    """CREATE UNIQUE INDEX notices_open ON notices (tenant_id, endpoint_id)
      WHERE sent_at IS NULL AND failed_at IS NULL""",
    "CREATE INDEX notices_sent ON notices (tenant_id, endpoint_id, sent_at DESC)",
    """CREATE INDEX notices_due ON notices (next_attempt_at)
      WHERE sent_at IS NULL AND failed_at IS NULL""",
]

RLS = [
    """DO $$
    DECLARE t text;
    BEGIN
      FOREACH t IN ARRAY ARRAY['invitations', 'audit_chain_heads', 'replay_tasks',
          'portal_links', 'portal_sessions', 'notices'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I'
          ' USING      (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), ''''))'
          ' WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), ''''))', t);
      END LOOP;
    END $$""",
]

GRANTS = [
    """GRANT SELECT, INSERT, UPDATE ON invitations, audit_chain_heads, replay_tasks,
      portal_links, portal_sessions TO webhook_app""",
    "GRANT SELECT ON notices TO webhook_app",  # the portal shows them (FR-END-06)
    "GRANT INSERT ON refresh_tokens TO webhook_app",  # reads go through lookup functions
    # worker: audit chain, bulk replay, notices, expiry of rotated secrets and tenant purge
    "GRANT SELECT, INSERT, UPDATE ON audit_chain_heads TO webhook_worker",
    "GRANT SELECT, UPDATE ON replay_tasks TO webhook_worker",
    "GRANT SELECT, INSERT, UPDATE ON notices TO webhook_worker",
    """GRANT DELETE ON invitations, replay_tasks, portal_links, portal_sessions, notices
      TO webhook_worker""",
    "GRANT SELECT (tenant_id, id) ON invitations, portal_links, portal_sessions TO webhook_worker",
    # lookup functions below
    "GRANT SELECT (tenant_id, id, email, role, expires_at, accepted_at, revoked_at, token_hash)"
    " ON invitations TO webhook_lookup",
    """GRANT SELECT (id, user_id, family_id, token_hash, expires_at, used_at, revoked_at),
      UPDATE (used_at, revoked_at), DELETE ON refresh_tokens TO webhook_lookup""",
    "GRANT SELECT (family_id) ON user_sessions TO webhook_lookup",
    """GRANT SELECT (tenant_id, application_id, token_hash, expires_at, redeemed_at, revoked_at),
      UPDATE (redeemed_at) ON portal_links TO webhook_lookup""",
    """GRANT SELECT (tenant_id, application_id, token_hash, csrf_hash, expires_at, revoked_at)
      ON portal_sessions TO webhook_lookup""",
    "GRANT SELECT (tenant_id, id, external_id, archived_at) ON applications TO webhook_lookup",
    "GRANT SELECT (tenant_id, user_id, role) ON memberships TO webhook_lookup",
    "GRANT SELECT (id, email) ON users TO webhook_lookup",
    "GRANT SELECT (id, status) ON tenants TO webhook_lookup",
    "GRANT SELECT (tenant_id, status) ON replay_tasks TO webhook_lookup",
    "GRANT SELECT (breaker_state) ON endpoints TO webhook_lookup",
    "GRANT SELECT (tenant_id, sent_at, failed_at, next_attempt_at) ON notices TO webhook_lookup",
]

FUNCTIONS = [
    # FR-AUTH-04: an invitation by the SHA-256 of its token, before the tenant is known
    """CREATE FUNCTION lookup.lookup_invitation(bytea)
      RETURNS TABLE (tenant_id text, id text, email text, role text, expires_at timestamptz,
                     accepted_at timestamptz, revoked_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT i.tenant_id, i.id, i.email, i.role, i.expires_at, i.accepted_at, i.revoked_at
        FROM public.invitations i JOIN public.tenants t ON t.id = i.tenant_id
        WHERE i.token_hash = $1 AND t.status = 'active'
      $$""",
    # FR-AUTH-03: use a refresh token once. A valid, unused token is marked used and returns
    # 'ok'; a token already used or revoked is reuse: its whole family (refresh tokens and
    # access tokens) is revoked and 'reused' returned. Unknown or expired: no row.
    """CREATE FUNCTION lookup.use_refresh_token(bytea)
      RETURNS TABLE (user_id text, family_id text, outcome text)
      LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
      #variable_conflict use_column
      DECLARE r record;
      BEGIN
        SELECT t.id, t.user_id, t.family_id, t.expires_at, t.used_at, t.revoked_at INTO r
        FROM public.refresh_tokens t WHERE t.token_hash = $1 FOR UPDATE;
        IF NOT FOUND OR r.expires_at <= now() THEN
          RETURN;
        END IF;
        IF r.used_at IS NOT NULL OR r.revoked_at IS NOT NULL THEN
          UPDATE public.refresh_tokens SET revoked_at = now()
          WHERE refresh_tokens.family_id = r.family_id AND refresh_tokens.revoked_at IS NULL;
          UPDATE public.user_sessions SET revoked_at = now()
          WHERE user_sessions.family_id = r.family_id AND user_sessions.revoked_at IS NULL;
          RETURN QUERY SELECT r.user_id, r.family_id, 'reused'::text;
          RETURN;
        END IF;
        UPDATE public.refresh_tokens SET used_at = now() WHERE refresh_tokens.id = r.id;
        RETURN QUERY SELECT r.user_id, r.family_id, 'ok'::text;
      END
      $$""",
    # logout: the session's whole family ends (access and refresh tokens)
    """CREATE FUNCTION lookup.revoke_family(bytea)
      RETURNS boolean
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        WITH s AS (SELECT family_id FROM public.user_sessions WHERE token_hash = $1),
        r AS (
          UPDATE public.refresh_tokens SET revoked_at = now()
          WHERE family_id IN (SELECT family_id FROM s) AND revoked_at IS NULL RETURNING 1),
        a AS (
          UPDATE public.user_sessions SET revoked_at = now()
          WHERE (token_hash = $1 OR family_id IN (SELECT family_id FROM s))
          AND revoked_at IS NULL RETURNING 1)
        SELECT (SELECT count(*) FROM a) + (SELECT count(*) FROM r) > 0
      $$""",
    """CREATE FUNCTION lookup.purge_refresh_tokens()
      RETURNS integer
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        WITH purged AS (
          DELETE FROM public.refresh_tokens WHERE id IN (
            SELECT id FROM public.refresh_tokens
            WHERE expires_at < now() - interval '1 day' LIMIT 5000)
          RETURNING 1)
        SELECT count(*)::integer FROM purged
      $$""",
    # FR-POR-01: redeem a portal link exactly once, while it is valid
    """CREATE FUNCTION lookup.redeem_portal_link(bytea)
      RETURNS TABLE (tenant_id text, application_id text)
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        UPDATE public.portal_links l SET redeemed_at = now()
        FROM public.tenants t
        WHERE l.token_hash = $1 AND l.redeemed_at IS NULL AND l.revoked_at IS NULL
        AND l.expires_at > now() AND t.id = l.tenant_id AND t.status = 'active'
        RETURNING l.tenant_id, l.application_id
      $$""",
    # FR-POR-02: a portal session by the SHA-256 of its cookie
    """CREATE FUNCTION lookup.lookup_portal_session(bytea)
      RETURNS TABLE (tenant_id text, application_id text, external_id text, csrf_hash bytea)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT s.tenant_id, s.application_id, a.external_id, s.csrf_hash
        FROM public.portal_sessions s
        JOIN public.applications a ON a.tenant_id = s.tenant_id AND a.id = s.application_id
        JOIN public.tenants t ON t.id = s.tenant_id
        WHERE s.token_hash = $1 AND s.revoked_at IS NULL AND s.expires_at > now()
        AND a.archived_at IS NULL AND t.status = 'active'
      $$""",
    # FR-END-06: the owners and admins to email about a tenant's notice
    """CREATE FUNCTION lookup.notice_recipients(text)
      RETURNS TABLE (email text)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT u.email FROM public.memberships m JOIN public.users u ON u.id = m.user_id
        WHERE m.tenant_id = $1 AND m.role IN ('owner','admin') ORDER BY u.email
      $$""",
]

FUNCTIONS.append(
    # the worker's chores: tenants with an open bulk replay or a notice due to be sent
    """CREATE FUNCTION lookup.chore_tenants()
      RETURNS TABLE (tenant_id text)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT tenant_id FROM public.replay_tasks WHERE status IN ('pending','running')
        UNION
        SELECT tenant_id FROM public.notices
        WHERE sent_at IS NULL AND failed_at IS NULL AND next_attempt_at <= now()
      $$"""
)

FUNCTIONS.append(
    # NFR-OBS-01: queue depth by status (unfinished jobs only) and endpoints by breaker state
    """CREATE FUNCTION lookup.queue_stats()
      RETURNS TABLE (kind text, name text, n integer)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT 'job', status, count(*)::integer FROM public.delivery_jobs
        WHERE status IN ('pending','retrying','in_flight') GROUP BY status
        UNION ALL
        SELECT 'breaker', breaker_state, count(*)::integer FROM public.endpoints
        WHERE enabled GROUP BY breaker_state
      $$"""
)

OWNERSHIP = [
    "ALTER FUNCTION lookup.queue_stats() OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.chore_tenants() OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.lookup_invitation(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.use_refresh_token(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.revoke_family(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.purge_refresh_tokens() OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.redeem_portal_link(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.lookup_portal_session(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.notice_recipients(text) OWNER TO webhook_lookup",
]

EXECUTE = [  # one caller role each (C.5.4)
    "REVOKE ALL ON ALL FUNCTIONS IN SCHEMA lookup FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION lookup.lookup_invitation(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.use_refresh_token(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.revoke_family(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.purge_refresh_tokens() TO webhook_worker",
    "GRANT EXECUTE ON FUNCTION lookup.redeem_portal_link(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.lookup_portal_session(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.notice_recipients(text) TO webhook_worker",
    "GRANT EXECUTE ON FUNCTION lookup.chore_tenants() TO webhook_worker",
    "GRANT EXECUTE ON FUNCTION lookup.queue_stats() TO webhook_worker",
]

STATEMENTS = TABLES + RLS + GRANTS + FUNCTIONS + OWNERSHIP + EXECUTE
