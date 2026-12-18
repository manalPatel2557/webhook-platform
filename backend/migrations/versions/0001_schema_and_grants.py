"""Schemas, the 15 V1.0 tables, their indexes and the role grants (C.5.3, C.5.4, C.5.7, DB-16).

The table SQL is design C.5.3, ordered so every referenced table exists first. Row-level
security and the lookup functions follow in migration 0002; the daily partitions of
`delivery_attempts` are created by `maintain-partitions` (DB-19), never by a migration.
The roles themselves are created by infra/postgres/init-roles.sh.
"""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


SCHEMAS = [
    "REVOKE CREATE ON SCHEMA public FROM PUBLIC",  # the PostgreSQL 15+ default, stated anyway
    "CREATE SCHEMA lookup",  # lookup functions (migration 0002); only the owner creates here
    "REVOKE ALL ON SCHEMA lookup FROM PUBLIC",
    # a plain owner may hand a function to webhook_lookup only while that role has CREATE here;
    # 0019, the last migration that does so, takes it back (ADR-0032)
    "GRANT CREATE ON SCHEMA lookup TO webhook_lookup",
]

TABLES = [
    """CREATE TABLE tenants (
      id                     text PRIMARY KEY CHECK (id ~ '^ten_[0-9A-HJKMNP-TV-Z]{26}$'),
      name                   text CHECK (length(name) BETWEEN 1 AND 100),
      status                 text NOT NULL DEFAULT 'active'
                             CHECK (status IN ('active','deleting','deleted')),
      response_capture       boolean NOT NULL DEFAULT false,
      deletion_requested_at  timestamptz,
      created_at             timestamptz NOT NULL DEFAULT now(),
      CHECK ((status = 'active') = (deletion_requested_at IS NULL)),
      CHECK ((status = 'deleted') = (name IS NULL))
    )""",
    """CREATE TABLE users (
      id             text PRIMARY KEY CHECK (id ~ '^usr_[0-9A-HJKMNP-TV-Z]{26}$'),
      email          text NOT NULL CHECK (email = lower(email) AND length(email) <= 254),
      password_hash  text NOT NULL,
      created_at     timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE UNIQUE INDEX users_email_uq ON users (email)",
    """CREATE TABLE user_sessions (
      id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      user_id     text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      token_hash  bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
      created_at  timestamptz NOT NULL DEFAULT now(),
      expires_at  timestamptz NOT NULL,
      revoked_at  timestamptz
    )""",
    """CREATE TABLE memberships (
      tenant_id   text NOT NULL REFERENCES tenants(id),
      user_id     text NOT NULL REFERENCES users(id),
      role        text NOT NULL CHECK (role IN ('owner','admin','developer','viewer')),
      created_at  timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, user_id)
    )""",
    """CREATE TABLE api_keys (
      tenant_id     text NOT NULL REFERENCES tenants(id),
      id            text NOT NULL CHECK (id ~ '^key_[0-9A-HJKMNP-TV-Z]{26}$'),
      name          text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
      secret_hash   bytea NOT NULL CHECK (length(secret_hash) = 32),
      scopes        text[] NOT NULL CHECK (cardinality(scopes) > 0 AND scopes <@ ARRAY[
                      'applications:read','applications:write','event_types:read',
                      'event_types:write','endpoints:read','endpoints:write','secrets:reveal',
                      'messages:read','messages:write','replay:write','portal:write']::text[]),
      created_by    text NOT NULL REFERENCES users(id),
      created_at    timestamptz NOT NULL DEFAULT now(),
      last_used_at  timestamptz,
      revoked_at    timestamptz,
      PRIMARY KEY (tenant_id, id)
    )""",
    "CREATE UNIQUE INDEX api_keys_id_uq ON api_keys (id)",
    """CREATE TABLE applications (
      tenant_id    text NOT NULL REFERENCES tenants(id),
      id           text NOT NULL CHECK (id ~ '^app_[0-9A-HJKMNP-TV-Z]{26}$'),
      name         text NOT NULL,
      external_id  text CHECK (external_id !~ '^app_'),
      archived_at  timestamptz,
      created_at   timestamptz NOT NULL DEFAULT now(),
      updated_at   timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, id)
    )""",
    """CREATE UNIQUE INDEX applications_external_id_uq
      ON applications (tenant_id, external_id) WHERE external_id IS NOT NULL""",
    r"""CREATE TABLE event_types (
      tenant_id    text NOT NULL REFERENCES tenants(id),
      name         text NOT NULL CHECK (name ~ '^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)*$'),
      description  text,
      archived_at  timestamptz,
      created_at   timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, name)
    )""",
    """CREATE TABLE endpoints (
      tenant_id              text NOT NULL,
      id                     text NOT NULL CHECK (id ~ '^ep_[0-9A-HJKMNP-TV-Z]{26}$'),
      application_id         text NOT NULL,
      url                    text NOT NULL,
      description            text CHECK (length(description) <= 255),
      deleted_at             timestamptz,
      enabled                boolean NOT NULL DEFAULT true,
      disabled_reason        text,
      disabled_at            timestamptz,
      last_success_at        timestamptz,
      gate_closed_at         timestamptz,
      gate_not_before        timestamptz,
      max_in_flight          integer NOT NULL DEFAULT 10 CHECK (max_in_flight BETWEEN 1 AND 100),
      last_claimed_at        timestamptz,
      breaker_state          text NOT NULL DEFAULT 'closed'
                             CHECK (breaker_state IN ('closed','open','half_open')),
      consecutive_failures   integer NOT NULL DEFAULT 0,
      breaker_open_until     timestamptz,
      created_at             timestamptz NOT NULL DEFAULT now(),
      updated_at             timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
    )""",
    r"""CREATE TABLE endpoint_filters (
      tenant_id    text NOT NULL,
      endpoint_id  text NOT NULL,
      pattern      text NOT NULL
                   CHECK (pattern = '*' OR pattern ~ '^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)*(\.\*)?$'),
      PRIMARY KEY (tenant_id, endpoint_id, pattern),
      FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
    )""",
    """CREATE TABLE endpoint_secrets (
      tenant_id         text NOT NULL,
      endpoint_id       text NOT NULL,
      version           integer NOT NULL CHECK (version > 0),
      scheme            text NOT NULL DEFAULT 'v1' CHECK (scheme IN ('v1','v2a')),
      ciphertext        bytea NOT NULL,
      public_key        bytea,
      nonce             bytea NOT NULL CHECK (length(nonce) = 12),
      wrapped_data_key  bytea NOT NULL,
      data_key_id       text NOT NULL,
      valid_from        timestamptz NOT NULL,
      valid_until       timestamptz,
      CHECK ((scheme = 'v2a') = (public_key IS NOT NULL AND length(public_key) = 32)),
      PRIMARY KEY (tenant_id, endpoint_id, version),
      FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
    )""",
    """CREATE TABLE messages (
      tenant_id       text NOT NULL,
      id              text NOT NULL CHECK (id ~ '^msg_[0-9A-HJKMNP-TV-Z]{26}$'),
      application_id  text NOT NULL,
      event_type      text NOT NULL,
      body            bytea NOT NULL,
      body_size       integer NOT NULL CHECK (body_size BETWEEN 1 AND 262144),
      created_at      timestamptz NOT NULL DEFAULT now(),
      CHECK (body_size = octet_length(body)),
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
    )""",
    """CREATE TABLE idempotency_records (
      tenant_id        text NOT NULL,
      idempotency_key  text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 255),
      fingerprint      bytea NOT NULL CHECK (length(fingerprint) = 32),
      message_id       text NOT NULL,
      response         jsonb NOT NULL,
      created_at       timestamptz NOT NULL DEFAULT now(),
      expires_at       timestamptz NOT NULL,
      PRIMARY KEY (tenant_id, idempotency_key),
      FOREIGN KEY (tenant_id, message_id) REFERENCES messages (tenant_id, id)
        ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED
    )""",
    """CREATE TABLE delivery_jobs (
      tenant_id         text NOT NULL,
      id                text NOT NULL CHECK (id ~ '^job_[0-9A-HJKMNP-TV-Z]{26}$'),
      message_id        text NOT NULL,
      endpoint_id       text NOT NULL,
      status            text NOT NULL CHECK (status IN
                          ('pending','in_flight','retrying','succeeded','dead','cancelled')),
      retry_class       text CHECK (retry_class IN ('long','short','disable','no_retry')),
      attempt_count     integer NOT NULL DEFAULT 0 CHECK (attempt_count BETWEEN 0 AND 10),
      short_failures    integer NOT NULL DEFAULT 0,
      next_attempt_at   timestamptz NOT NULL DEFAULT now(),
      lease_owner       text,
      lease_until       timestamptz,
      fencing_token     bigint NOT NULL DEFAULT 0,
      last_error_class  text,
      cancel_reason     text,
      replay_of_job_id  text,
      created_at        timestamptz NOT NULL DEFAULT now(),
      updated_at        timestamptz NOT NULL DEFAULT now(),
      finished_at       timestamptz,
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, message_id)  REFERENCES messages (tenant_id, id),
      FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id),
      FOREIGN KEY (tenant_id, replay_of_job_id) REFERENCES delivery_jobs (tenant_id, id)
        ON DELETE SET NULL (replay_of_job_id),
      CHECK ((lease_owner IS NULL) = (lease_until IS NULL)),
      CHECK ((status = 'in_flight') = (lease_owner IS NOT NULL)),
      CHECK ((status IN ('succeeded','dead','cancelled')) = (finished_at IS NOT NULL))
    )""",
    """CREATE TABLE delivery_attempts (
      tenant_id         text NOT NULL,
      id                text NOT NULL CHECK (id ~ '^att_[0-9A-HJKMNP-TV-Z]{26}$'),
      job_id            text NOT NULL,
      attempt_number    integer NOT NULL CHECK (attempt_number > 0),
      fencing_token     bigint NOT NULL,
      worker_id         text NOT NULL,
      started_at        timestamptz NOT NULL,
      finished_at       timestamptz,
      status_code       integer,
      latency_ms        integer,
      error_class       text,
      response_excerpt  text CHECK (octet_length(response_excerpt) <= 4096),
      PRIMARY KEY (tenant_id, id, started_at),
      FOREIGN KEY (tenant_id, job_id) REFERENCES delivery_jobs (tenant_id, id)
    ) PARTITION BY RANGE (started_at)""",
    """CREATE TABLE audit_events (
      tenant_id    text NOT NULL REFERENCES tenants(id),
      id           bigint GENERATED ALWAYS AS IDENTITY,
      occurred_at  timestamptz NOT NULL DEFAULT now(),
      actor_type   text NOT NULL CHECK (actor_type IN ('user','api_key','system')),
      actor_id     text,
      action       text NOT NULL,
      target_type  text,
      target_id    text,
      request_id   text,
      details      jsonb NOT NULL DEFAULT '{}',
      prev_hash    bytea,
      hash         bytea,
      PRIMARY KEY (tenant_id, id)
    )""",
]

INDEXES = [  # C.5.7; api_keys_id_uq is above with its table
    """CREATE INDEX delivery_jobs_due ON delivery_jobs (tenant_id, next_attempt_at, id)
      WHERE status IN ('pending','retrying')""",
    """CREATE INDEX delivery_jobs_leases ON delivery_jobs (tenant_id, lease_until)
      WHERE status = 'in_flight'""",
    """CREATE INDEX delivery_jobs_due_global ON delivery_jobs (next_attempt_at, tenant_id)
      WHERE status IN ('pending','retrying')""",
    """CREATE INDEX delivery_jobs_endpoint
      ON delivery_jobs (tenant_id, endpoint_id, status, created_at)""",
    "CREATE INDEX delivery_jobs_message ON delivery_jobs (tenant_id, message_id)",
    # Not unique: a partitioned table cannot enforce uniqueness without started_at (DB-08)
    """CREATE INDEX delivery_attempts_job
      ON delivery_attempts (tenant_id, job_id, attempt_number)""",
    """CREATE INDEX delivery_attempts_open ON delivery_attempts (tenant_id, job_id)
      WHERE finished_at IS NULL""",
    """CREATE INDEX messages_list
      ON messages (tenant_id, application_id, created_at DESC, id DESC)""",
    "CREATE INDEX idempotency_records_expiry ON idempotency_records (expires_at)",
    "CREATE INDEX endpoints_fanout ON endpoints (tenant_id, application_id) WHERE enabled",
]

GRANTS = [  # DB-16; the lookup role's grants come with its functions in migration 0002
    "GRANT USAGE ON SCHEMA public, lookup TO webhook_app, webhook_worker",
    # API: full DML on tenant tables, filtered by RLS (0002), with these exceptions
    """GRANT SELECT, INSERT, UPDATE, DELETE ON memberships, applications, event_types, endpoints,
      endpoint_filters, endpoint_secrets, messages, idempotency_records, delivery_jobs,
      delivery_attempts TO webhook_app""",
    """GRANT SELECT (tenant_id, id, name, scopes, created_by, created_at, last_used_at,
      revoked_at), INSERT, UPDATE, DELETE ON api_keys TO webhook_app""",  # never secret_hash
    "GRANT SELECT, INSERT ON audit_events TO webhook_app",
    "GRANT INSERT ON user_sessions TO webhook_app",  # reads go through lookup functions
    "GRANT SELECT, INSERT ON users TO webhook_app",
    """GRANT INSERT, SELECT, UPDATE (name, response_capture, status, deletion_requested_at)
      ON tenants TO webhook_app""",
    # Worker: the queue, read access to what it sends, operational endpoint columns only
    "GRANT SELECT, INSERT, UPDATE, DELETE ON delivery_jobs, delivery_attempts TO webhook_worker",
    "GRANT SELECT ON endpoints, endpoint_secrets, messages TO webhook_worker",
    """GRANT UPDATE (last_success_at, last_claimed_at, gate_closed_at, gate_not_before, enabled,
      disabled_reason, disabled_at, updated_at, breaker_state, consecutive_failures,
      breaker_open_until) ON endpoints TO webhook_worker""",
    # retention, expiry, soft-delete cleanup and tenant deletion (C.8.9, DB-17)
    """GRANT DELETE ON messages, idempotency_records, endpoint_secrets, applications, endpoints,
      endpoint_filters, event_types, api_keys, memberships TO webhook_worker""",
    """GRANT SELECT (id, status, response_capture, deletion_requested_at), UPDATE (name, status)
      ON tenants TO webhook_worker""",
    "GRANT INSERT ON audit_events TO webhook_worker",
]

STATEMENTS = SCHEMAS + TABLES + INDEXES + GRANTS
