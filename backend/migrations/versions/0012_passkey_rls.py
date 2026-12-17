"""Enable forced RLS on passkey tables and route login credential lookup through lookup schema.

Passkeys are user-scoped (not tenant-scoped):
- `passkey_credentials` isolates reads/inserts by `app.user_id`; unauthenticated login
  resolves and updates a credential through `lookup.get_passkey` / `lookup.use_passkey`.
- `passkey_challenges` isolates authenticated registration challenges by `app.user_id` and
  allows anonymous login challenges only when `app.user_id` is unset.
"""

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "ALTER TABLE passkey_credentials ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE passkey_credentials FORCE ROW LEVEL SECURITY",
    """CREATE POLICY own_passkeys ON passkey_credentials
      USING (user_id = NULLIF(current_setting('app.user_id', true), ''))
      WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), ''))""",
    "ALTER TABLE passkey_challenges ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE passkey_challenges FORCE ROW LEVEL SECURITY",
    """CREATE POLICY passkey_challenge_isolation ON passkey_challenges
      USING (
        (user_id IS NULL AND NULLIF(current_setting('app.user_id', true), '') IS NULL)
        OR user_id = NULLIF(current_setting('app.user_id', true), '')
      )
      WITH CHECK (
        (user_id IS NULL AND NULLIF(current_setting('app.user_id', true), '') IS NULL)
        OR user_id = NULLIF(current_setting('app.user_id', true), '')
      )""",
    "REVOKE UPDATE ON passkey_credentials FROM webhook_app",
    """GRANT SELECT (credential_id, user_id, public_key, sign_count),
      UPDATE (sign_count, last_used_at) ON passkey_credentials TO webhook_lookup""",
    """CREATE FUNCTION lookup.get_passkey(bytea)
      RETURNS TABLE (user_id text, public_key bytea, sign_count bigint)
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT user_id, public_key, sign_count
        FROM public.passkey_credentials
        WHERE credential_id = $1
        FOR UPDATE
      $$""",
    """CREATE FUNCTION lookup.use_passkey(bytea, bigint)
      RETURNS void
      LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        UPDATE public.passkey_credentials
        SET sign_count = $2, last_used_at = now()
        WHERE credential_id = $1
      $$""",
    "ALTER FUNCTION lookup.get_passkey(bytea) OWNER TO webhook_lookup",
    "ALTER FUNCTION lookup.use_passkey(bytea, bigint) OWNER TO webhook_lookup",
    "REVOKE ALL ON FUNCTION lookup.get_passkey(bytea) FROM PUBLIC",
    "REVOKE ALL ON FUNCTION lookup.use_passkey(bytea, bigint) FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION lookup.get_passkey(bytea) TO webhook_app",
    "GRANT EXECUTE ON FUNCTION lookup.use_passkey(bytea, bigint) TO webhook_app",
]
