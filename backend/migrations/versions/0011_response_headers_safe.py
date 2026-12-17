"""Store allowlisted, redacted receiver response headers on attempts (FR-LOG-07, DR-05)."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE delivery_attempts"
        " ADD COLUMN response_headers_safe text"
        " CHECK (octet_length(response_headers_safe) <= 4096)"
    )


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")
