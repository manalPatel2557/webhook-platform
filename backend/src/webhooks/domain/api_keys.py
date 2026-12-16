"""API keys (FR-KEY-01 to 03, DB-09, design C.8.2).

A key is `whk_<key id>_<secret>`, where the secret is 32 random bytes in base64url. Only the
SHA-256 of the secret is stored, so the database cannot reproduce a key; the caller sees the
whole key once, at creation. Lists show the prefix `whk_<key id>`, never the secret.
"""

import re
from dataclasses import dataclass
from datetime import datetime

KEY_PREFIX = "whk_"

SCOPES = frozenset(
    {
        "applications:read",
        "applications:write",
        "event_types:read",
        "event_types:write",
        "endpoints:read",
        "endpoints:write",
        "secrets:reveal",
        "messages:read",
        "messages:write",
        "replay:write",
        "portal:write",  # create portal links and end portal sessions (FR-POR-01, 03)
    }
)


@dataclass(frozen=True)
class ApiKey:
    id: str
    name: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None

    @property
    def prefix(self) -> str:
        return KEY_PREFIX + self.id


@dataclass(frozen=True)
class StoredApiKey:
    """What key authentication reads through `lookup.lookup_api_key` (C.5.4)."""

    tenant_id: str
    secret_hash: bytes
    scopes: list[str]
    revoked_at: datetime | None


# the key ID itself contains an underscore, and base64url secrets may too: match the whole shape
_KEY = re.compile(r"whk_(key_[0-9A-HJKMNP-TV-Z]{26})_([A-Za-z0-9_-]{43})")


def format_key(key_id: str, secret: str) -> str:
    return f"{KEY_PREFIX}{key_id}_{secret}"


def parse_key(token: str) -> tuple[str, str] | None:
    """(key ID, secret) of a well-formed key, else None."""
    match = _KEY.fullmatch(token)
    return (match[1], match[2]) if match else None


def allows(scopes: frozenset[str], scope: str) -> bool:
    """Each `:write` scope includes its `:read` scope (C.8.2)."""
    return scope in scopes or (
        scope.endswith(":read") and scope.removesuffix(":read") + ":write" in scopes
    )
