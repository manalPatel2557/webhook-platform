"""V2 Sprint 2: ordered delivery (FR-DEL-15) and daily usage + tenant plans (FR-BIL-01..03).

- `endpoints.ordered`: serialises jobs per ordering key (or endpoint-wide when `ordering_key`
  is NULL); `delivery_jobs.seq` gives a strict insert order alongside `created_at`.
- `tenants.plan` and monthly/resource limits (`monthly_message_limit`, `application_limit`,
  `endpoint_limit`): set by the operator CLI (`set-plan`); NULL means unlimited.
- `daily_usage`: per-tenant per-UTC-day counters (`messages_accepted`, `delivery_attempts`,
  `bytes_delivered`) with forced tenant RLS.
- `lookup.due_tenants`: skips ordered jobs blocked behind an earlier unfinished job of the
  same `(tenant_id, endpoint_id, ordering_key)` so workers do not spin on blocked queues.
"""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "ALTER TABLE endpoints ADD COLUMN ordered boolean NOT NULL DEFAULT false",
    """ALTER TABLE messages ADD COLUMN ordering_key text
      CHECK (ordering_key IS NULL OR length(ordering_key) BETWEEN 1 AND 128)""",
    """ALTER TABLE delivery_jobs ADD COLUMN ordering_key text
      CHECK (ordering_key IS NULL OR length(ordering_key) BETWEEN 1 AND 128)""",
    "ALTER TABLE delivery_jobs ADD COLUMN seq bigint GENERATED ALWAYS AS IDENTITY NOT NULL",
    """CREATE INDEX delivery_jobs_ordered_head
      ON delivery_jobs (tenant_id, endpoint_id, COALESCE(ordering_key, ''), created_at, seq)
      WHERE status IN ('pending', 'retrying', 'in_flight')""",
    """ALTER TABLE tenants
      ADD COLUMN plan text NOT NULL DEFAULT 'free' CHECK (length(plan) BETWEEN 1 AND 32),
      ADD COLUMN monthly_message_limit integer
        CHECK (monthly_message_limit IS NULL OR monthly_message_limit >= 0),
      ADD COLUMN application_limit integer
        CHECK (application_limit IS NULL OR application_limit >= 0),
      ADD COLUMN endpoint_limit integer
        CHECK (endpoint_limit IS NULL OR endpoint_limit >= 0)""",
    """CREATE TABLE daily_usage (
      tenant_id          text NOT NULL REFERENCES tenants(id),
      usage_date         date NOT NULL,
      messages_accepted  bigint NOT NULL DEFAULT 0 CHECK (messages_accepted >= 0),
      delivery_attempts  bigint NOT NULL DEFAULT 0 CHECK (delivery_attempts >= 0),
      bytes_delivered    bigint NOT NULL DEFAULT 0 CHECK (bytes_delivered >= 0),
      PRIMARY KEY (tenant_id, usage_date)
    )""",
    "ALTER TABLE daily_usage ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE daily_usage FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON daily_usage
      USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))""",
    "GRANT SELECT, INSERT, UPDATE ON daily_usage TO webhook_app",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON daily_usage TO webhook_worker",
    "GRANT SELECT (ordered) ON endpoints TO webhook_lookup",
    "GRANT SELECT (ordering_key, created_at, seq) ON delivery_jobs TO webhook_lookup",
    """CREATE OR REPLACE FUNCTION lookup.due_tenants(integer)
      RETURNS TABLE (tenant_id text, due_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT t.id, d.due_at
        FROM public.tenants t
        CROSS JOIN LATERAL (SELECT least(
          (SELECT j.next_attempt_at
           FROM public.delivery_jobs j
           JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
           WHERE j.tenant_id = t.id AND j.status IN ('pending','retrying')
             AND j.next_attempt_at <= now()
             AND e.enabled
             AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
             AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())
             AND (NOT e.ordered OR NOT EXISTS (
               SELECT 1 FROM public.delivery_jobs earlier
               WHERE earlier.tenant_id = j.tenant_id
                 AND earlier.endpoint_id = j.endpoint_id
                 AND COALESCE(earlier.ordering_key, '') = COALESCE(j.ordering_key, '')
                 AND earlier.status IN ('pending', 'retrying', 'in_flight')
                 AND (earlier.created_at, earlier.seq) < (j.created_at, j.seq)
             ))
           ORDER BY j.next_attempt_at
           LIMIT 1),
          (SELECT min(j.next_attempt_at)
           FROM public.delivery_jobs j
           JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
           WHERE j.tenant_id = t.id AND j.status = 'in_flight' AND j.lease_until < now()
             AND ((j.attempt_count < 10 AND e.enabled
                   AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
                   AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())
                   AND (NOT e.ordered OR NOT EXISTS (
                     SELECT 1 FROM public.delivery_jobs earlier
                     WHERE earlier.tenant_id = j.tenant_id
                       AND earlier.endpoint_id = j.endpoint_id
                       AND COALESCE(earlier.ordering_key, '') = COALESCE(j.ordering_key, '')
                       AND earlier.status IN ('pending', 'retrying', 'in_flight')
                       AND (earlier.created_at, earlier.seq) < (j.created_at, j.seq)
                   )))
                  OR j.attempt_count >= 10 OR NOT e.enabled))
        ) AS due_at) d
        WHERE d.due_at IS NOT NULL
        ORDER BY d.due_at
        LIMIT $1
      $$""",
]
