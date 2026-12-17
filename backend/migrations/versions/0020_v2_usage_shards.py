"""V2 optimisation: shard the `daily_usage` counter row (FR-BIL-01, NFR-PERF-07 run 4).

Every accepted message and every RECORD updated the same (tenant, day) row, so ingestion
transactions and RECORD (which holds its endpoint lock, DB-15) queued on one row lock.
Writers now add to one of 16 rows per (tenant, day) picked at random; readers SUM them.
"""

from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """ALTER TABLE daily_usage
      ADD COLUMN shard smallint NOT NULL DEFAULT 0 CHECK (shard BETWEEN 0 AND 15)""",
    "ALTER TABLE daily_usage DROP CONSTRAINT daily_usage_pkey",
    "ALTER TABLE daily_usage ADD PRIMARY KEY (tenant_id, usage_date, shard)",
]
