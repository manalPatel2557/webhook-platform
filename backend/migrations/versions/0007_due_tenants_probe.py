"""`due_tenants()` probes each tenant through an index instead of grouping every due job (CR-11).

The 0002 version grouped all due jobs on every call, so its cost grew with the backlog
(134 ms at 95k due jobs, called by every worker on every pass). This version returns the same
rows (DB-04): for each tenant it reads the earliest claimable job from `delivery_jobs_due`
(ORDER BY next_attempt_at LIMIT 1) and the earliest settleable expired lease from
`delivery_jobs_leases`, so the cost grows with the number of tenants, not jobs.
"""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "GRANT SELECT (id) ON tenants TO webhook_lookup",
    # shortcut: the probe walks past jobs of paused endpoints one by one; a tenant whose oldest
    # due jobs all sit behind one long 429 pause costs a longer walk. Fine at V1 scale.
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
           ORDER BY j.next_attempt_at
           LIMIT 1),
          (SELECT min(j.next_attempt_at)
           FROM public.delivery_jobs j
           JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
           WHERE j.tenant_id = t.id AND j.status = 'in_flight' AND j.lease_until < now()
             AND ((j.attempt_count < 10 AND e.enabled
                   AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
                   AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now()))
                  OR j.attempt_count >= 10 OR NOT e.enabled))
        ) AS due_at) d
        WHERE d.due_at IS NOT NULL
        ORDER BY d.due_at
        LIMIT $1
      $$""",
]
