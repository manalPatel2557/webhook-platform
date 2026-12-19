"""`due_tenants()` no longer reads the backlog of a tenant that cannot send (NFR-REL-03, CR-27).

Same rows and filters as migration 0013, with two changes:

- A tenant with no usable endpoint (all disabled, paused or with an open breaker) is settled by one
  look at its endpoints. Before, every due job was read to find that none could be sent.
- PL/pgSQL instead of SQL, so each worker connection can keep the query plan between calls.

A tenant with one usable endpoint is still searched job by job. CREATE OR REPLACE keeps the
owner and the grants.
"""

from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """CREATE OR REPLACE FUNCTION lookup.due_tenants(integer)
      RETURNS TABLE (tenant_id text, due_at timestamptz)
      LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
      #variable_conflict use_column
      BEGIN
        RETURN QUERY
        SELECT t.id, d.due_at
        FROM public.tenants t
        CROSS JOIN LATERAL (SELECT least(
          CASE WHEN EXISTS (
            SELECT 1 FROM public.endpoints usable
            WHERE usable.tenant_id = t.id AND usable.enabled
              AND (usable.gate_not_before IS NULL OR usable.gate_not_before <= now())
              AND (usable.breaker_open_until IS NULL OR usable.breaker_open_until <= now())
          ) THEN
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
           LIMIT 1) END,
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
        LIMIT $1;
      END
      $$""",
]
