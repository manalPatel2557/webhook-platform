"""After-V1.1 Should items: endpoint rate limit, per-application quota, passkeys.

- `endpoints.rate_limit` (FR-END-04): deliveries per second, NULL for no limit.
- `applications.endpoint_quota` (FR-END-07): default 50, set by the operator (cli/admin.py).
- `passkey_credentials`, `passkey_challenges` (FR-AUTH-02, C.5.3 "Passkey credential"): global
  like `users`; a challenge is single-use and expires after 5 minutes.
"""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """ALTER TABLE endpoints ADD COLUMN rate_limit integer
      CHECK (rate_limit BETWEEN 1 AND 1000)""",
    """ALTER TABLE applications ADD COLUMN endpoint_quota integer NOT NULL DEFAULT 50
      CHECK (endpoint_quota BETWEEN 1 AND 1000)""",
    """CREATE TABLE passkey_credentials (
      credential_id  bytea PRIMARY KEY CHECK (octet_length(credential_id) <= 1023),
      user_id        text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      public_key     bytea NOT NULL,
      sign_count     bigint NOT NULL DEFAULT 0,
      created_at     timestamptz NOT NULL DEFAULT now(),
      last_used_at   timestamptz
    )""",
    "CREATE INDEX passkey_credentials_user ON passkey_credentials (user_id)",
    """CREATE TABLE passkey_challenges (
      id          text PRIMARY KEY,
      challenge   bytea NOT NULL,
      user_id     text REFERENCES users(id) ON DELETE CASCADE,
      expires_at  timestamptz NOT NULL
    )""",
    "CREATE INDEX passkey_challenges_expiry ON passkey_challenges (expires_at)",
    """GRANT SELECT (credential_id, user_id, public_key, sign_count), INSERT,
      UPDATE (sign_count, last_used_at) ON passkey_credentials TO webhook_app""",
    "GRANT SELECT, INSERT, DELETE ON passkey_challenges TO webhook_app",
]
