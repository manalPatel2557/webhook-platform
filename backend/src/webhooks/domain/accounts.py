"""Users, memberships and sessions (FR-AUTH-01, DB-14)."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

SESSION_LIFETIME = timedelta(hours=1)  # DB-14
SESSION_PREFIX = "whs_"  # C.8.2: Authorization: Bearer whs_<token>

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@dataclass(frozen=True)
class User:
    id: str
    email: str
    password_hash: str


@dataclass(frozen=True)
class Membership:
    tenant_id: str
    tenant_name: str
    role: str


@dataclass(frozen=True)
class Tenant:
    id: str
    name: str
    status: str
    response_capture: bool
    created_at: datetime


@dataclass(frozen=True)
class TenantMember:
    """The authenticated principal of a session route, after X-Tenant-Id is checked."""

    user_id: str
    tenant_id: str
    role: str


@dataclass(frozen=True)
class Principal:
    """Who is calling a tenant route, and what they may do there (C.8.2, FR-AUTH-05)."""

    tenant_id: str
    actor_type: str  # user or api_key, as in audit_events
    actor_id: str
    scopes: frozenset[str]


@dataclass(frozen=True)
class StoredSession:
    user_id: str
    expires_at: datetime
    revoked_at: datetime | None

    def is_valid(self, now: datetime) -> bool:
        return self.revoked_at is None and now < self.expires_at


def normalise_email(email: str) -> str:
    """Lower-case and trim, so `Ann@X.io` and `ann@x.io` are one account (users_email_uq)."""
    email = email.strip().lower()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        raise ValueError("not a valid email address")
    return email
