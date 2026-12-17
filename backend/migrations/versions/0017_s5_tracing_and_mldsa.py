"""V2 Sprint 5: OpenTelemetry trace propagation and ML-DSA-65 signing (FR-OPS-08, FR-SEC-08).

- `delivery_jobs.traceparent text`: carries W3C traceparent from API ingestion to the worker
  (no transaction is held open between them).
- `endpoint_secrets`: adds scheme `'mldsa65'` with 1952-byte NIST FIPS 204 ML-DSA-65 public keys.
"""

from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "ALTER TABLE delivery_jobs ADD COLUMN traceparent text",
    """DO $$
    DECLARE r record;
    BEGIN
      FOR r IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'endpoint_secrets'::regclass
          AND contype = 'c'
          AND pg_get_constraintdef(oid) LIKE '%v2a%'
      LOOP
        EXECUTE format('ALTER TABLE endpoint_secrets DROP CONSTRAINT %I', r.conname);
      END LOOP;
    END $$""",
    """ALTER TABLE endpoint_secrets
      ADD CONSTRAINT endpoint_secrets_scheme_check
      CHECK (scheme IN ('v1', 'v2a', 'mldsa65'))""",
    """ALTER TABLE endpoint_secrets
      ADD CONSTRAINT endpoint_secrets_pubkey_check CHECK (
        (scheme = 'v1' AND public_key IS NULL)
        OR (scheme = 'v2a' AND public_key IS NOT NULL AND length(public_key) = 32)
        OR (scheme = 'mldsa65' AND public_key IS NOT NULL AND length(public_key) = 1952)
      )""",
]
