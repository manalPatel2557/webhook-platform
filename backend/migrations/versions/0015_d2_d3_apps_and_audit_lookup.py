"""D2 & D3: partial unique external_id on active applications, and lookup.audit_chain_heads().

- `applications_external_id_uq`: archived applications release their external_id (WHERE
  archived_at IS NULL), so creating a new application with the same external_id succeeds.
- `lookup.audit_chain_heads()`: SECURITY DEFINER owned by `webhook_lookup`, executable by
  the database owner role so DR-13 checkpoint exports work without SUPERUSER/BYPASSRLS.
"""

from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "DROP INDEX applications_external_id_uq",
    """CREATE UNIQUE INDEX applications_external_id_uq
      ON applications (tenant_id, external_id)
      WHERE external_id IS NOT NULL AND archived_at IS NULL""",
    "GRANT SELECT (tenant_id, last_hash, updated_at) ON audit_chain_heads TO webhook_lookup",
    """CREATE FUNCTION lookup.audit_chain_heads()
      RETURNS TABLE (tenant_id text, last_hash bytea, updated_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT tenant_id, last_hash, updated_at
        FROM public.audit_chain_heads
        ORDER BY tenant_id
      $$""",
    "ALTER FUNCTION lookup.audit_chain_heads() OWNER TO webhook_lookup",
    "REVOKE ALL ON FUNCTION lookup.audit_chain_heads() FROM PUBLIC",
    """DO $$
    BEGIN
      EXECUTE format('GRANT EXECUTE ON FUNCTION lookup.audit_chain_heads() TO %I', current_user);
    END $$""",
]
