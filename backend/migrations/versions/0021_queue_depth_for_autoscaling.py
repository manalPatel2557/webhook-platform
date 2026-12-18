"""Queue depth for the autoscaler (NFR-SCAL-04, ADR-0034).

KEDA has no tenant, so forced RLS showed it an empty `delivery_jobs` and it never scaled.
`lookup.due_job_count(max_n)` counts the jobs a worker could claim now, across tenants, with the
endpoint filters of `lookup.due_tenants`. It stops at `max_n`, so a poll costs the same at any
backlog. Its one caller is `webhook_scaler`, a role that can read nothing else.
"""

from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "GRANT CREATE ON SCHEMA lookup TO webhook_lookup",  # needed to own a function here (ADR-0032)
    # shortcut: counts the jobs of an ordered endpoint that wait behind an earlier one; they only
    # make the autoscaler start workers early. Filter them if ordered backlogs become common.
    """CREATE FUNCTION lookup.due_job_count(max_n integer)
      RETURNS integer
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT count(*)::integer FROM (
          SELECT 1
          FROM public.delivery_jobs j
          JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
          WHERE j.status IN ('pending','retrying') AND j.next_attempt_at <= now()
            AND e.enabled
            AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
            AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())
          LIMIT least(max_n, 10000)
        ) AS due
      $$""",
    "ALTER FUNCTION lookup.due_job_count(integer) OWNER TO webhook_lookup",
    "REVOKE ALL ON FUNCTION lookup.due_job_count(integer) FROM PUBLIC",
    "REVOKE CREATE ON SCHEMA lookup FROM webhook_lookup",
    # a cluster initialised before this role existed has no autoscaler either; init-roles.sh makes
    # the same grants when it adds the role later
    """DO $$ BEGIN
      IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'webhook_scaler') THEN
        GRANT USAGE ON SCHEMA lookup TO webhook_scaler;
        GRANT EXECUTE ON FUNCTION lookup.due_job_count(integer) TO webhook_scaler;
      END IF;
    END $$""",
]
