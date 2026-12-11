"""Audit events (FR-KEY-03, FR-OPS-07). Append-only for the app roles; never secrets or tokens."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AuditEvent:
    tenant_id: str
    actor_type: str  # user, api_key or system
    actor_id: str | None
    action: str  # for example api_key.created, api_key.revoked
    target_type: str | None = None
    target_id: str | None = None
    request_id: str | None = None
