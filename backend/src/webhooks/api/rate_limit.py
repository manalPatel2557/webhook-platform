"""Rate limits per credential and per source IP (FR-OPS-05, T4, R4, FR-POR-03).

Buckets: every request counts against its source IP; a request with a credential also counts
against that credential (an API key by its ID; a session or portal cookie by a hash prefix,
never the token). Sign-in, registration, refresh, portal links and redemption have a small
per-IP limit of their own. Excess gets 429 `rate_limited` with Retry-After.
"""

import hashlib
import os
import re

from fastapi import Request

from webhooks.domain.api_keys import KEY_PREFIX, parse_key
from webhooks.domain.portal import COOKIE

WINDOW = 60  # seconds
_SENSITIVE = re.compile(
    r"^/v1/auth/(login|register|refresh|passkeys/login(/options)?)$"
    r"|^/v1/apps/[^/]+/portal-links$|^/portal/redeem$"
)
_INBOUND = re.compile(r"^/v1/in/([^/]+)$")


def _limit(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def buckets(request: Request) -> list[tuple[str, int]]:
    """(bucket, limit per minute) pairs this request counts against."""
    ip = (request.client.host if request.client and request.client.host else None) or "unknown"
    found = [(f"ip:{ip}", _limit("WEBHOOK_RATE_IP_PER_MIN", 600))]
    if _SENSITIVE.match(request.url.path):
        found.append((f"auth:{ip}", _limit("WEBHOOK_RATE_AUTH_PER_MIN", 20)))
    if inbound := _INBOUND.match(request.url.path):
        found.append((f"inb:{inbound.group(1)}", _limit("WEBHOOK_RATE_INBOUND_PER_MIN", 600)))
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth[:7].lower() == "bearer " else request.cookies.get(COOKIE, "")
    per_credential = _limit("WEBHOOK_RATE_KEY_PER_MIN", 1200)
    parsed = parse_key(token) if token.startswith(KEY_PREFIX) else None
    if parsed is not None:
        found.append((f"key:{parsed[0]}", per_credential))  # the key ID, never the secret
    elif token:
        found.append((f"tok:{hashlib.sha256(token.encode()).hexdigest()[:24]}", per_credential))
    return found
