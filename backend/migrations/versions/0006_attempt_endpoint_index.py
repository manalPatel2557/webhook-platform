"""An endpoint's attempt list from an index (route 31, NFR-PERF-04, CR-09).

Listing one endpoint's attempts joined every attempt to its job and sorted them all (8.4 s
at 1M attempts). Attempts now carry their job's `endpoint_id`, written once at ATTEMPT START
(a job never changes endpoint), so the list reads (tenant, endpoint, started_at DESC) directly.
The index is created on the partitioned table, so every partition, present and future, gets it.
"""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "ALTER TABLE delivery_attempts ADD COLUMN endpoint_id text",
    # RLS is forced even for the owner (0002): lift it for the backfill only, in this transaction
    "ALTER TABLE delivery_attempts NO FORCE ROW LEVEL SECURITY",
    """UPDATE delivery_attempts a SET endpoint_id = j.endpoint_id FROM delivery_jobs j
      WHERE j.tenant_id = a.tenant_id AND j.id = a.job_id""",
    "ALTER TABLE delivery_attempts FORCE ROW LEVEL SECURITY",
    "ALTER TABLE delivery_attempts ALTER COLUMN endpoint_id SET NOT NULL",
    """CREATE INDEX delivery_attempts_endpoint
      ON delivery_attempts (tenant_id, endpoint_id, started_at DESC, id DESC)""",
]
