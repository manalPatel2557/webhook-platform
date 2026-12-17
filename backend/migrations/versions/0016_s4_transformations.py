"""V2 Sprint 4: declarative payload transformations (FR-TRN-01, FR-TRN-02, D6).

- `endpoints.transform jsonb`: declarative template validated on save (<= 16 KiB).
- `delivery_jobs.body bytea NULL` (+ `body_size` and optional sealing columns): NULL uses the
  message body; non-NULL stores the transformed envelope bytes once at job creation so
  retries and replays sign and deliver the exact stored bytes (DB-07).
"""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """ALTER TABLE endpoints ADD COLUMN transform jsonb
      CHECK (transform IS NULL OR jsonb_typeof(transform) = 'object')""",
    """ALTER TABLE delivery_jobs
      ADD COLUMN body bytea,
      ADD COLUMN body_size integer,
      ADD COLUMN body_nonce bytea CHECK (body_nonce IS NULL OR length(body_nonce) = 12),
      ADD COLUMN body_wrapped_key bytea,
      ADD COLUMN body_key_id text""",
    """ALTER TABLE delivery_jobs
      ADD CONSTRAINT delivery_jobs_body_seal_check
      CHECK ((body_nonce IS NULL) = (body_wrapped_key IS NULL)
         AND (body_nonce IS NULL) = (body_key_id IS NULL))""",
    """ALTER TABLE delivery_jobs
      ADD CONSTRAINT delivery_jobs_body_present_check
      CHECK ((body IS NOT NULL) = (body_size IS NOT NULL)
         AND (body IS NOT NULL OR body_nonce IS NULL))""",
    # bulk replay in the worker seals transformed bodies when the tenant encrypts payloads
    "GRANT SELECT (encrypt_payloads) ON tenants TO webhook_worker",
]
