"""Could items: event type schemas, custom endpoint headers, payload encryption at rest.

- `event_types.schema` (FR-APP-03): a JSON Schema the message `data` must match; NULL for none.
- `endpoints.headers_*` (FR-END-08): the custom headers as one sealed JSON object, sealed like
  a signing secret (NFR-SEC-04); `header_names` lets the API show them masked without the key.
- `tenants.encrypt_payloads` (FR-SEC-05): when on, new message bodies are stored sealed.
  `messages.body` then holds the ciphertext (16 bytes longer: the GCM tag) and the `body_*`
  columns the nonce and wrapped data key; `body_size` stays the plaintext size.
"""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    "ALTER TABLE event_types ADD COLUMN schema jsonb",
    """ALTER TABLE endpoints ADD COLUMN header_names text[] NOT NULL DEFAULT '{}',
      ADD COLUMN headers_ciphertext bytea, ADD COLUMN headers_nonce bytea,
      ADD COLUMN headers_wrapped_key bytea, ADD COLUMN headers_key_id text,
      ADD CONSTRAINT endpoints_headers_sealed CHECK ((headers_ciphertext IS NULL)
        = (headers_nonce IS NULL) AND (headers_nonce IS NULL) = (headers_wrapped_key IS NULL)
        AND (headers_wrapped_key IS NULL) = (headers_key_id IS NULL))""",
    "ALTER TABLE tenants ADD COLUMN encrypt_payloads boolean NOT NULL DEFAULT false",
    "GRANT UPDATE (encrypt_payloads) ON tenants TO webhook_app",
    """ALTER TABLE messages ADD COLUMN body_nonce bytea, ADD COLUMN body_wrapped_key bytea,
      ADD COLUMN body_key_id text""",
    # the 0001 size check assumed plaintext; it had no name, so find it by its definition
    """DO $$ DECLARE c text; BEGIN
      SELECT conname INTO STRICT c FROM pg_constraint WHERE conrelid = 'messages'::regclass
        AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%octet_length(body)%';
      EXECUTE format('ALTER TABLE messages DROP CONSTRAINT %I', c);
    END $$""",
    """ALTER TABLE messages ADD CONSTRAINT messages_body_sealed CHECK (
      (body_nonce IS NULL) = (body_wrapped_key IS NULL)
      AND (body_wrapped_key IS NULL) = (body_key_id IS NULL)
      AND octet_length(body) = body_size + CASE WHEN body_nonce IS NULL THEN 0 ELSE 16 END)""",
]
