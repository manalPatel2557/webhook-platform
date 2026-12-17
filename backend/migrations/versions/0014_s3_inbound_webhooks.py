"""V2 Sprint 3: inbound webhooks (FR-INB-01 to FR-INB-03).

- `inbound_sources`: per-application inbound webhook endpoints with sealed verification
  secrets (standard_v1 or raw-body hmac_sha256).
- Forced tenant RLS on `inbound_sources`; `webhook_app` cannot SELECT the sealed secret
  columns directly.
- `lookup.lookup_inbound_source(text)`: SECURITY DEFINER lookup for unauthenticated
  `POST /v1/in/{source_id}` before the tenant is known.
"""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """CREATE TABLE inbound_sources (
      tenant_id          text NOT NULL REFERENCES tenants(id),
      id                 text NOT NULL CHECK (id ~ '^inb_[0-9A-HJKMNP-TV-Z]{26}$'),
      application_id     text NOT NULL,
      name               text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
      event_type         text NOT NULL,
      scheme             text NOT NULL CHECK (scheme IN ('standard_v1', 'hmac_sha256')),
      header_name        text,
      encoding           text,
      ciphertext         bytea NOT NULL,
      nonce              bytea NOT NULL CHECK (length(nonce) = 12),
      wrapped_data_key   bytea NOT NULL,
      data_key_id        text NOT NULL,
      enabled            boolean NOT NULL DEFAULT true,
      created_at         timestamptz NOT NULL DEFAULT now(),
      updated_at         timestamptz NOT NULL DEFAULT now(),
      CHECK ((scheme = 'standard_v1') = (header_name IS NULL AND encoding IS NULL)),
      CHECK (scheme <> 'hmac_sha256' OR (
        header_name IS NOT NULL
        AND header_name ~ '^[A-Za-z0-9!#$%&''*+.^_`|~-]{1,64}$'
        AND encoding IN ('hex', 'base64')
      )),
      PRIMARY KEY (tenant_id, id),
      FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
        ON DELETE CASCADE,
      FOREIGN KEY (tenant_id, event_type) REFERENCES event_types (tenant_id, name)
    )""",
    "CREATE UNIQUE INDEX inbound_sources_id_uq ON inbound_sources (id)",
    (
        "CREATE INDEX inbound_sources_app ON inbound_sources"
        " (tenant_id, application_id, created_at DESC, id DESC)"
    ),
    "ALTER TABLE inbound_sources ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE inbound_sources FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON inbound_sources
      USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))""",
    """GRANT SELECT (tenant_id, id, application_id, name, event_type, scheme, header_name,
      encoding, enabled, created_at, updated_at), INSERT, UPDATE, DELETE
      ON inbound_sources TO webhook_app""",
    "GRANT SELECT (tenant_id, id), DELETE ON inbound_sources TO webhook_worker",
    """GRANT SELECT (tenant_id, id, application_id, event_type, scheme, header_name, encoding,
      ciphertext, nonce, wrapped_data_key, data_key_id, enabled)
      ON inbound_sources TO webhook_lookup""",
    "GRANT SELECT (tenant_id, name, archived_at) ON event_types TO webhook_lookup",
    """CREATE FUNCTION lookup.lookup_inbound_source(text)
      RETURNS TABLE (
        tenant_id text,
        id text,
        application_id text,
        event_type text,
        scheme text,
        header_name text,
        encoding text,
        ciphertext bytea,
        nonce bytea,
        wrapped_data_key bytea,
        data_key_id text,
        enabled boolean
      )
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
      AS $$
        SELECT s.tenant_id, s.id, s.application_id, s.event_type, s.scheme,
               s.header_name, s.encoding, s.ciphertext, s.nonce,
               s.wrapped_data_key, s.data_key_id, s.enabled
        FROM public.inbound_sources s
        JOIN public.tenants t ON t.id = s.tenant_id
        JOIN public.applications a ON a.tenant_id = s.tenant_id AND a.id = s.application_id
        JOIN public.event_types et ON et.tenant_id = s.tenant_id AND et.name = s.event_type
        WHERE s.id = $1 AND t.status = 'active' AND a.archived_at IS NULL AND et.archived_at IS NULL
      $$""",
    "ALTER FUNCTION lookup.lookup_inbound_source(text) OWNER TO webhook_lookup",
    "REVOKE ALL ON FUNCTION lookup.lookup_inbound_source(text) FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION lookup.lookup_inbound_source(text) TO webhook_app",
]
