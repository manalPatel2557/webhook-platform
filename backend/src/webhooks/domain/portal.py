"""The customer portal (FR-POR-01 to 03).

A tenant creates a link for one application: a 256-bit random token, stored only as its
SHA-256, valid 10 minutes and redeemable once. Redeeming it gives a session for that one
application, at most 60 minutes, in an HttpOnly, Secure, SameSite=Strict cookie, and a CSRF
token that every state-changing request must echo in `X-CSRF-Token`.
"""

from dataclasses import dataclass
from datetime import timedelta

LINK_LIFETIME = timedelta(minutes=10)
SESSION_LIFETIME = timedelta(minutes=60)
LINK_PREFIX = "whpl_"
SESSION_PREFIX = "whps_"
COOKIE = "wh_portal"
# what an end customer may do (FR-POR-02): manage endpoints, rotate and reveal secrets,
# read logs and replay; never send messages or manage the tenant
SCOPES = frozenset(
    {"endpoints:read", "endpoints:write", "secrets:reveal", "messages:read", "replay:write"}
)


@dataclass(frozen=True)
class PortalSession:
    tenant_id: str
    application_id: str
    external_id: str | None
    csrf_hash: bytes
