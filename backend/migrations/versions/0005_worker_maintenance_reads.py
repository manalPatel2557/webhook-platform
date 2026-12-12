"""Column reads the maintenance loop needs (DB-16, DB-17, C.5.8).

0001 granted the worker DELETE on these tables for retention, cleanup and tenant deletion,
but a DELETE can only filter on columns its role may SELECT. These are exactly the key and
date columns the batched deletes read; `api_keys.secret_hash` stays unreadable.
"""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "GRANT SELECT (tenant_id, id, archived_at) ON applications TO webhook_worker",
    "GRANT SELECT (tenant_id, name) ON event_types TO webhook_worker",
    "GRANT SELECT (tenant_id, id) ON api_keys TO webhook_worker",
    "GRANT SELECT (tenant_id, user_id) ON memberships TO webhook_worker",
    """GRANT SELECT (tenant_id, idempotency_key, expires_at) ON idempotency_records
      TO webhook_worker""",
]
