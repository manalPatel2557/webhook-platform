"""Ports: the interfaces services depend on (design C.3).

Adapters in `db/` and `security/` implement these Protocols; entry points build the adapters
and pass them in. Each repository port is added with the service that first calls it, so its
records are designed against real use. `Clock` is in core.
"""

import builtins
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timedelta
from typing import Protocol

from webhooks.domain.accounts import Membership, StoredSession, Tenant, User
from webhooks.domain.api_keys import ApiKey, StoredApiKey
from webhooks.domain.applications import Application
from webhooks.domain.audit import AuditEvent
from webhooks.domain.delivery import Decision, Lease, Outcome, Started
from webhooks.domain.endpoints import Endpoint
from webhooks.domain.event_types import EventType
from webhooks.domain.logs import (
    Attempt,
    AttemptStatus,
    MessageDetail,
    MessageFilter,
    MessageSummary,
)
from webhooks.domain.messages import Accepted, IdempotencyRecord
from webhooks.domain.secrets import SealedSecret, SecretVersion


class TenantRepository(Protocol):
    """`tenants` has no RLS: every call names the tenant explicitly."""

    async def add(self, tenant_id: str, name: str) -> None: ...

    async def request_deletion(self, tenant_id: str) -> datetime | None:
        """`active` to `deleting` (DB-17); the request time, or None if not active."""
        ...

    async def get(self, tenant_id: str) -> Tenant | None: ...

    async def update_settings(
        self, tenant_id: str, *, name: str | None, response_capture: bool | None
    ) -> None:
        """Change only the fields given (not None)."""
        ...


class UserRepository(Protocol):
    async def get(self, user_id: str) -> User | None: ...

    async def get_by_email(self, email: str) -> User | None: ...

    async def add(self, user: User) -> None:
        """Raises ConflictError if the email is taken."""
        ...


class MembershipRepository(Protocol):
    async def add(self, tenant_id: str, user_id: str, role: str) -> None: ...

    async def list_for_user(self, user_id: str) -> list[Membership]:
        """Memberships in active tenants; needs the user context (DB-10)."""
        ...

    async def role_of(self, user_id: str, tenant_id: str) -> str | None:
        """The user's role in that tenant, if it is active."""
        ...


class SessionRepository(Protocol):
    async def add(self, user_id: str, token_hash: bytes, expires_at: datetime) -> None: ...

    async def lookup(self, token_hash: bytes) -> StoredSession | None: ...

    async def revoke(self, token_hash: bytes) -> bool: ...


# A list position: the (created_at, id) of the last row a page showed (C.8.4)
After = tuple[datetime, str] | None


class ApiKeyRepository(Protocol):
    async def revoke_all(self) -> None:
        """Every key of the tenant in context (DB-17)."""
        ...

    async def add(
        self, key: ApiKey, secret_hash: bytes, created_by: str, tenant_id: str
    ) -> None: ...

    async def list(self, limit: int, after: After) -> list[ApiKey]:
        """Newest first, in the current tenant."""
        ...

    async def lookup(self, key_id: str) -> StoredApiKey | None:
        """Any tenant's key by ID, for authentication; needs no tenant context."""
        ...

    async def touch_last_used(self, key_id: str) -> None:
        """Record use, at most about once a minute per key (FR-KEY-02)."""
        ...

    async def revoke(self, key_id: str) -> bool | None:
        """True if revoked now, False if it was already revoked, None if no such key."""
        ...


class ApplicationRepository(Protocol):
    """Archived applications are invisible to every method (C.8.6 Deleting)."""

    async def add(self, app: Application) -> None:
        """Raises ConflictError if the external ID is taken."""
        ...

    async def get(self, ref: str) -> Application | None:
        """By `app_` ID, or else by external ID."""
        ...

    async def list(self, limit: int, after: After) -> list[Application]: ...

    async def update(
        self, app_id: str, *, name: str | None, external_id: str | None, set_external_id: bool
    ) -> None:
        """Change the name if given; set (or clear) the external ID if set_external_id."""
        ...

    async def archive(self, app_id: str) -> None: ...


class EventTypeRepository(Protocol):
    async def add(self, event_type: EventType) -> None:
        """Raises ConflictError if the name exists, archived or not."""
        ...

    async def list(self, limit: int, after: After, include_archived: bool) -> list[EventType]: ...

    async def set_description(self, name: str, description: str | None) -> EventType | None:
        """The updated type, or None if there is no unarchived type of that name."""
        ...

    async def archive(self, name: str) -> bool:
        """False if there is no unarchived type of that name."""
        ...

    async def unknown(self, names: builtins.list[str]) -> builtins.list[str]:
        """Those of `names` that are not registered or are archived (DB-02)."""
        ...


class EndpointRepository(Protocol):
    """Deleted endpoints are invisible to every method except the bulk disable."""

    async def add(self, endpoint: Endpoint) -> None: ...

    async def disable_every(self, reason: str) -> builtins.list[str]:
        """Every enabled endpoint of the tenant in context; their IDs (DB-17)."""
        ...

    async def count_locked(self, application_id: str) -> int:
        """Non-deleted endpoints of the application, holding its row lock until commit so two
        creations cannot both pass the quota."""
        ...

    async def get(self, application_id: str, endpoint_id: str) -> Endpoint | None: ...

    async def list(self, application_id: str, limit: int, after: After) -> list[Endpoint]: ...

    async def update(
        self,
        endpoint_id: str,
        *,
        url: str | None,
        description: str | None,
        set_description: bool,
        filters: builtins.list[str] | None,
    ) -> None:
        """Change what is given; `filters` replaces the whole list."""
        ...

    async def enable(self, endpoint_id: str) -> None:
        """Clears the disable fields and the 429 gate."""
        ...

    async def disable(self, endpoint_id: str, reason: str) -> None: ...

    async def delete(self, endpoint_id: str) -> None:
        """Marks it deleted and disabled; rows stay for history (C.8.6 Deleting)."""
        ...

    async def disable_all(self, application_id: str, reason: str) -> builtins.list[str]:
        """Disables every enabled endpoint of the application; returns their IDs."""
        ...

    async def list_enabled(self, application_id: str) -> builtins.list[Endpoint]:
        """For fan-out: at most the quota of 50 (DB-11)."""
        ...

    async def lock_for_record(self, endpoint_id: str) -> tuple[bool, datetime]:
        """Locks the endpoint; returns whether it is enabled, and the database time."""
        ...

    async def record_success(self, endpoint_id: str, started_at: datetime) -> None: ...

    async def close_gate(self, endpoint_id: str, pause: timedelta) -> None: ...


class IngestionRepository(Protocol):
    """The ingestion transaction (C.5.5): claim the key first, then the message and its jobs."""

    async def claim_idempotency_key(
        self, key: str, fingerprint: bytes, response: Accepted, expires_at: datetime
    ) -> bool:
        """False if a live record holds the key; an expired one is taken over (DB-03)."""
        ...

    async def read_idempotency(self, key: str) -> IdempotencyRecord | None: ...

    async def add_message(self, application_id: str, accepted: Accepted, body: bytes) -> None: ...

    async def add_jobs(
        self, message_id: str, endpoint_ids: list[str], due_at: datetime
    ) -> None: ...


class SecretRepository(Protocol):
    async def add_version(self, endpoint_id: str, secret: SecretVersion) -> None: ...

    async def active_versions(self, endpoint_id: str, now: datetime) -> list[SecretVersion]:
        """Versions valid at `now`, oldest first."""
        ...

    async def all_versions(self) -> list[tuple[str, SecretVersion]]:
        """Every stored version of the tenant's secrets as (endpoint ID, version) (DR-14)."""
        ...


class JobRepository(Protocol):
    """The API's cancel, and the worker's queue (C.5.6). Writes after a claim are fenced."""

    async def cancel_waiting(self, endpoint_ids: list[str], reason: str) -> int:
        """Pending and retrying jobs become cancelled; in-flight attempts finish (FR-END-09)."""
        ...

    async def due_tenants(self, limit: int) -> list[str]: ...

    async def claim(
        self, tenant_id: str, worker_id: str, max_endpoints: int, per_endpoint_cap: int
    ) -> list[Lease]:
        """The only way a job becomes in_flight."""
        ...

    async def start_attempt(self, lease: Lease, worker_id: str) -> Started | None: ...

    async def renew(self, lease: Lease) -> bool: ...

    async def defer(self, lease: Lease, delay: timedelta) -> bool: ...

    async def finish_job(
        self, lease: Lease, decision: Decision, error_class: str | None
    ) -> bool: ...

    async def finish_attempt(self, lease: Lease, started: Started, outcome: Outcome) -> int: ...

    async def attempt_finished(self, lease: Lease, started: Started) -> bool: ...

    async def delivery_input(self, lease: Lease) -> tuple[str, bytes, bool] | None:
        """(endpoint URL, stored body bytes, the tenant's response capture) while the lease
        holds, else None."""
        ...

    async def originals(self, message_id: str) -> dict[str, str]:
        """Each endpoint that got a job for the message, with its newest job (FR-LOG-03)."""
        ...

    async def add_replays(
        self, message_id: str, replay_of: dict[str, str]
    ) -> builtins.list[tuple[str, str]]:
        """A pending job per endpoint, linked to the job it replays; (endpoint, new job)."""
        ...


class LogRepository(Protocol):
    """Reads for routes 28-31; lists never return bodies (FR-LOG-06)."""

    async def list_messages(
        self, application_id: str, where: MessageFilter, limit: int, after: After
    ) -> builtins.list[MessageSummary]: ...

    async def get_message(self, application_id: str, message_id: str) -> MessageDetail | None: ...

    async def list_attempts(
        self,
        *,
        message_id: str | None = None,
        endpoint_id: str | None = None,
        status: AttemptStatus | None = None,
        since: datetime | None = None,
        limit: int,
        after: After,
    ) -> builtins.list[Attempt]: ...


class MaintenanceRepository(Protocol):
    """The worker's housekeeping (C.5.8, DB-17, C.8.6 deleting). Each purge deletes at most
    BATCH rows of the tenant in context and returns how many."""

    async def tenants(self) -> builtins.list[tuple[str, str]]:
        """(id, status) of every tenant not yet deleted; `tenants` has no RLS."""
        ...

    async def purge_sessions(self) -> int: ...

    async def purge_idempotency(self) -> int: ...

    async def purge_retention(self, days: int) -> int: ...

    async def remove_deleted_resources(self) -> int: ...

    async def purge_tenant(self) -> int:
        """One batch of the tenant's rows, children first; 0 when nothing more can go now."""
        ...

    async def finish_tenant_deletion(self, tenant_id: str) -> None:
        """Clear the name and mark it deleted, unless a send is still in flight."""
        ...


class UrlGuard(Protocol):
    async def check(self, url: str) -> list[str]:
        """The checked IP addresses; raises HttpsRequiredError or UrlNotAllowedError
        (FR-END-02, FR-END-10)."""
        ...


class Transport(Protocol):
    """The only way out to a customer server (FR-END-02, FR-DEL-02, FR-DEL-09)."""

    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        """POST `body` to `address`, with the URL's host as Host and TLS name. Network
        failures come back as an Outcome, never as an exception. With `capture`, the first
        4 KB of the response come back redacted as the excerpt (FR-LOG-02)."""
        ...


# signature_header(msg_id, timestamp, body, keys) of security/signing.py (FR-DEL-01)
Signer = Callable[[str, int, bytes, Sequence[bytes]], str]


class AuditLog(Protocol):
    async def append(self, event: AuditEvent) -> None: ...


class Repositories(Protocol):
    """The repositories of one transaction."""

    @property
    def tenants(self) -> TenantRepository: ...

    @property
    def users(self) -> UserRepository: ...

    @property
    def memberships(self) -> MembershipRepository: ...

    @property
    def sessions(self) -> SessionRepository: ...

    @property
    def api_keys(self) -> ApiKeyRepository: ...

    @property
    def audit(self) -> AuditLog: ...

    @property
    def applications(self) -> ApplicationRepository: ...

    @property
    def event_types(self) -> EventTypeRepository: ...

    @property
    def endpoints(self) -> EndpointRepository: ...

    @property
    def secrets(self) -> SecretRepository: ...

    @property
    def ingestion(self) -> IngestionRepository: ...

    @property
    def jobs(self) -> JobRepository: ...

    @property
    def logs(self) -> LogRepository: ...

    @property
    def maintenance(self) -> MaintenanceRepository: ...


class UnitOfWork(Protocol):
    """Opens one transaction; commits when the block ends, rolls back if it raises.

    This is the only place the tenant or user context is set, from the authenticated
    principal (CLAUDE.md invariant).
    """

    def begin(
        self, *, tenant_id: str | None = None, user_id: str | None = None
    ) -> AbstractAsyncContextManager[Repositories]: ...


class PasswordHasher(Protocol):
    """Argon2id (FR-AUTH-01). Both calls are slow on purpose; run them off the event loop."""

    def hash(self, password: str) -> str: ...

    def verify(self, password_hash: str, password: str) -> bool: ...


class SecretCipher(Protocol):
    """Envelope encryption of secrets (NFR-SEC-04); `context` is bound as associated data."""

    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret: ...

    async def open(self, sealed: SealedSecret, context: bytes) -> bytes: ...


class KeyProvider(Protocol):
    """Wraps and unwraps data keys for envelope encryption (FR-SEC-06, NFR-SEC-04)."""

    key_id: str  # the master key new data keys are wrapped with

    async def wrap(self, data_key: bytes) -> bytes: ...

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes: ...
