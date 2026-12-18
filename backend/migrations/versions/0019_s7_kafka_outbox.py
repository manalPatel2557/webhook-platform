"""V2 Sprint 7: Kafka transactional outbox and lookup function (NFR-SCAL-02).

- `job_outbox`: append-only pointer rows inserted atomically with `delivery_jobs` so the
  outbox relay publishes every job to Kafka without losing rows or dual-write drift.
- `lookup.pending_outbox_tenants()`: SECURITY DEFINER owned by `webhook_lookup`, returning
  tenants that have unpublished outbox rows for the worker relay.
"""

from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """CREATE TABLE job_outbox (
      tenant_id    text NOT NULL,
      seq          bigint GENERATED ALWAYS AS IDENTITY,
      job_id       text NOT NULL,
      endpoint_id  text NOT NULL,
      ordering_key text,
      created_at   timestamptz NOT NULL DEFAULT now(),
      published_at timestamptz,
      PRIMARY KEY (tenant_id, seq),
      FOREIGN KEY (tenant_id, job_id)
        REFERENCES delivery_jobs (tenant_id, id) ON DELETE CASCADE
    )""",
    "CREATE INDEX job_outbox_pending_idx ON job_outbox (seq) WHERE published_at IS NULL",
    "ALTER TABLE job_outbox ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE job_outbox FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON job_outbox
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))""",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON job_outbox TO webhook_app, webhook_worker",
    "GRANT SELECT ON job_outbox TO webhook_lookup",
    """CREATE FUNCTION lookup.pending_outbox_tenants(max_n integer)
      RETURNS TABLE (tenant_id text)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT o.tenant_id
        FROM public.job_outbox o
        WHERE o.published_at IS NULL
        GROUP BY o.tenant_id
        ORDER BY min(o.seq)
        LIMIT max_n
      $$""",
    "ALTER FUNCTION lookup.pending_outbox_tenants(integer) OWNER TO webhook_lookup",
    "REVOKE ALL ON FUNCTION lookup.pending_outbox_tenants(integer) FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION lookup.pending_outbox_tenants(integer) TO webhook_worker",
    # only the owner creates in this schema (C.5.4); a later migration that adds a lookup
    # function grants this and revokes it again itself
    "REVOKE CREATE ON SCHEMA lookup FROM webhook_lookup",
]
