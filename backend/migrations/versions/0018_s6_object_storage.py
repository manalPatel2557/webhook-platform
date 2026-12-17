"""V2 Sprint 6: S3 destinations and S3 retention archives (FR-DST-02, FR-OPS-09).

- `endpoints.kind` (`http`, `s3`, `kafka`) + sealed `destination_*` columns so credentials
  are never stored in plaintext (NFR-SEC-04).
- `archived_days`: tracks tenant-days whose expired messages have been uploaded and verified in
  object storage before retention purge deletes them.
"""

from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """ALTER TABLE endpoints
      ADD COLUMN kind text NOT NULL DEFAULT 'http' CHECK (kind IN ('http', 's3', 'kafka')),
      ADD COLUMN destination_ciphertext bytea,
      ADD COLUMN destination_nonce bytea
        CHECK (destination_nonce IS NULL OR length(destination_nonce) = 12),
      ADD COLUMN destination_wrapped_key bytea,
      ADD COLUMN destination_key_id text,
      ADD CONSTRAINT endpoints_destination_sealed_chk CHECK (
        (destination_ciphertext IS NULL) = (destination_nonce IS NULL)
        AND (destination_ciphertext IS NULL) = (destination_wrapped_key IS NULL)
        AND (destination_ciphertext IS NULL) = (destination_key_id IS NULL)
      )""",
    """CREATE TABLE archived_days (
      tenant_id     text NOT NULL,
      archive_date  date NOT NULL,
      object_key    text NOT NULL,
      message_count integer NOT NULL CHECK (message_count >= 0),
      sha256_hex    text NOT NULL,
      archived_at   timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, archive_date),
      FOREIGN KEY (tenant_id) REFERENCES tenants (id)
    )""",
    "ALTER TABLE archived_days ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE archived_days FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON archived_days
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))""",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON archived_days TO webhook_app, webhook_worker",
]
