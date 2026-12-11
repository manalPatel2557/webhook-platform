"""API keys (FR-KEY-01 to 03, DB-09, design C.8.2).

A key is `whk_<key id>_<secret>`, where the secret is 32 random bytes in base64url. Only the
SHA-256 of the secret is stored, so the database cannot reproduce a key; the caller sees the
whole key once, at creation. Lists show the prefix `whk_<key id>`, never the secret.
"""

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
    }
)  # `portal:write` joins in V1.1 (the database CHECK already allows it)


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


def format_key(key_id: str, secret: str) -> str:
    return f"{KEY_PREFIX}{key_id}_{secret}"
