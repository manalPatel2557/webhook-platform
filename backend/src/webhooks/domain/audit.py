"""Audit events (FR-KEY-03, FR-OPS-07). Append-only for the app roles; never secrets or tokens."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AuditEvent:
    tenant_id: str
    actor_type: str  # user, api_key or system
    actor_id: str | None
    action: str  # for example api_key.created, api_key.revoked
    target_type: str | None = None
    target_id: str | None = None
    request_id: str | None = None


GENESIS = bytes(32)  # prev_hash of a tenant's first event (FR-OPS-01)


def chain_hash(prev_hash: bytes, event: AuditEvent, occurred_at: datetime) -> bytes:
    """SHA-256 over the previous link and a canonical JSON of the event (FR-OPS-01).

    Changing, removing or reordering any event breaks every later link; a verifier (FR-OPS-02)
    recomputes the chain from GENESIS with this function.
    """
    canonical = json.dumps(
        [
            event.tenant_id,
            occurred_at.isoformat(),
            event.actor_type,
            event.actor_id,
            event.action,
            event.target_type,
            event.target_id,
            event.request_id,
        ],
        separators=(",", ":"),
    )
    return hashlib.sha256(prev_hash + canonical.encode()).digest()


@dataclass(frozen=True)
class StoredAuditEvent:
    id: int
    occurred_at: datetime
    event: AuditEvent
    hash: bytes | None
    prev_hash: bytes | None = None


def first_break(events: list[StoredAuditEvent], prev: bytes) -> tuple[int | None, bytes]:
    """FR-OPS-02: the ID of the first event whose link does not match, and the running hash.

    Events are one tenant's, oldest first, continuing from `prev`. Events written before the
    chain existed (no hash) are skipped; the first chained event follows GENESIS.
    """
    for stored in events:
        if stored.hash is None:
            continue
        if stored.prev_hash != prev or chain_hash(prev, stored.event, stored.occurred_at) != (
            stored.hash
        ):
            return stored.id, prev
        prev = stored.hash
    return None, prev
