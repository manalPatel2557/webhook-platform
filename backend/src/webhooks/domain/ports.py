"""Ports: the interfaces services depend on (design C.3).

Adapters in `db/` and `security/` implement these Protocols; entry points build the adapters
and pass them in. Each repository port is added with the service that first calls it, so its
records are designed against real use. `Clock` is in core.
"""

import builtins
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from webhooks.domain.accounts import Invitation, Member, Membership, StoredSession, Tenant, User
from webhooks.domain.api_keys import ApiKey, StoredApiKey
from webhooks.domain.applications import Application
from webhooks.domain.audit import AuditEvent, StoredAuditEvent
from webhooks.domain.delivery import Decision, DeliveryInput, Lease, Outcome, Started
from webhooks.domain.endpoints import Endpoint
from webhooks.domain.event_types import EventType
from webhooks.domain.inbound import InboundSource, StoredInboundSource
from webhooks.domain.logs import (
    Attempt,
    AttemptStatus,
    MessageDetail,
    MessageFilter,
    MessageSummary,
    ReplayPage,
    ReplayTask,
)
from webhooks.domain.messages import Accepted, IdempotencyRecord, JobSpec, OutboxEntry
from webhooks.domain.notices import Notice
from webhooks.domain.portal import PortalSession
from webhooks.domain.secrets import SealedSecret, SecretVersion
from webhooks.domain.usage import DailyUsage


class TenantRepository(Protocol):
    """`tenants` has no RLS: every call names the tenant explicitly."""

    async def add(self, tenant_id: str, name: str) -> None: ...

    async def request_deletion(self, tenant_id: str) -> datetime | None:
        """`active` to `deleting` (DB-17); the request time, or None if not active."""
        ...

    async def get(self, tenant_id: str) -> Tenant | None: ...

    async def lock_for_limit(self, tenant_id: str) -> Tenant | None:
        """Lock the tenant row when enforcing plan limits concurrently (FR-BIL-02)."""
        ...

    async def set_plan(
        self,
        tenant_id: str,
        *,
        plan: str,
        monthly_message_limit: int | None,
        application_limit: int | None,
        endpoint_limit: int | None,
    ) -> bool:
        """Operator-only plan and limit update (FR-BIL-02); False if tenant does not exist."""
        ...

    async def update_settings(
        self,
        tenant_id: str,
        *,
        name: str | None,
        response_capture: bool | None,
        encrypt_payloads: bool | None = None,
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
    async def add(
        self, user_id: str, token_hash: bytes, expires_at: datetime, family_id: str | None = None
    ) -> None: ...

    async def add_refresh(
        self, user_id: str, family_id: str, token_hash: bytes, expires_at: datetime
    ) -> None: ...

    async def use_refresh(self, token_hash: bytes) -> tuple[str, str, str] | None:
        """(user, family, 'ok' or 'reused'); a reuse has revoked the whole family. None if
        the token is unknown or expired (FR-AUTH-03)."""
        ...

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

    async def set_endpoint_quota(self, app_id: str, quota: int) -> bool:
        """FR-END-07, operator only; False if the application does not exist."""
        ...

    async def count_active(self) -> int:
        """Non-archived applications of the tenant in context (FR-BIL-02)."""
        ...


class EventTypeRepository(Protocol):
    async def add(self, event_type: EventType) -> tuple[EventType, bool]:
        """Insert or restore an archived event type; returns `(stored, restored)`.

        Raises ConflictError if an active event type with the same name exists.
        """
        ...

    async def list(self, limit: int, after: After, include_archived: bool) -> list[EventType]: ...

    async def update(
        self,
        name: str,
        *,
        description: str | None,
        set_description: bool,
        schema: dict[str, object] | None = None,
        set_schema: bool = False,
    ) -> EventType | None:
        """The updated type, or None if there is no unarchived type of that name."""
        ...

    async def get_active(self, name: str) -> EventType | None:
        """The registered, unarchived type of that name, with its schema (FR-APP-03)."""
        ...

    async def archive(self, name: str) -> bool:
        """False if there is no unarchived type of that name."""
        ...

    async def unknown(self, names: builtins.list[str]) -> builtins.list[str]:
        """Those of `names` that are not registered or are archived (DB-02)."""
        ...


class EndpointRepository(Protocol):
    """Deleted endpoints are invisible to every method except the bulk disable."""

    async def add(
        self,
        endpoint: Endpoint,
        headers: SealedSecret | None = None,
        destination: SealedSecret | None = None,
    ) -> None: ...

    async def disable_every(self, reason: str) -> builtins.list[str]:
        """Every enabled endpoint of the tenant in context; their IDs (DB-17)."""
        ...

    async def count_locked(self, application_id: str) -> tuple[int, int]:
        """Non-deleted endpoints of the application and its quota (FR-END-07), holding its row
        lock until commit so two creations cannot both pass the quota."""
        ...

    async def count_tenant_active(self) -> int:
        """Non-deleted endpoints across the tenant in context (FR-BIL-02)."""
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
        max_in_flight: int | None = None,
        rate_limit: int | None = None,
        set_rate_limit: bool = False,
        headers: SealedSecret | None = None,
        header_names: builtins.list[str] | None = None,
        ordered: bool | None = None,
        transform: dict[str, Any] | None = None,
        set_transform: bool = False,
    ) -> None:
        """Change what is given; `filters` replaces the whole list. `header_names` not None
        replaces the custom headers with `headers` (None and [] remove them, FR-END-08)."""
        ...

    async def disable_failing(self, reason: str) -> builtins.list[str]:
        """FR-END-05: disable endpoints with no success for 5 days and a failure in the last
        day; returns their IDs."""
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

    async def count_failure(self, endpoint_id: str, threshold: int, cooldown: timedelta) -> None:
        """A failure that counts for the circuit breaker (FR-DEL-07)."""
        ...


class IngestionRepository(Protocol):
    """The ingestion transaction (C.5.5): claim the key first, then the message and its jobs."""

    async def claim_idempotency_key(
        self, key: str, fingerprint: bytes, response: Accepted, expires_at: datetime
    ) -> bool:
        """False if a live record holds the key; an expired one is taken over (DB-03)."""
        ...

    async def read_idempotency(self, key: str) -> IdempotencyRecord | None: ...

    async def add_message(
        self,
        application_id: str,
        accepted: Accepted,
        body: bytes,
        sealed: SealedSecret | None,
        ordering_key: str | None = None,
    ) -> None:
        """`sealed` given: it is stored in place of `body`, whose length is kept (FR-SEC-05)."""
        ...

    async def add_jobs(
        self,
        message_id: str,
        endpoint_ids: list[str],
        due_at: datetime,
        ordering_key: str | None = None,
        specs: list[JobSpec] | None = None,
        traceparent: str | None = None,
        *,
        write_outbox: bool = False,
    ) -> None: ...


class UsageRepository(Protocol):
    """Per-tenant per-UTC-day usage counters (FR-BIL-01 to 03)."""

    async def record_message(self, usage_date: date) -> None: ...

    async def record_attempt(self, usage_date: date, bytes_delivered: int) -> None: ...

    async def month_messages(self, month_start: date, month_end: date) -> int: ...

    async def daily_range(self, since: date, until: date) -> list[DailyUsage]: ...


class InboundSourceRepository(Protocol):
    """Inbound webhook sources (FR-INB-01 to FR-INB-03)."""

    async def add(self, source: InboundSource, secret: SealedSecret) -> None: ...

    async def get(self, application_id: str, source_id: str) -> InboundSource | None: ...

    async def list(self, application_id: str, limit: int, after: After) -> list[InboundSource]: ...

    async def update(
        self,
        source_id: str,
        *,
        name: str | None = None,
        event_type: str | None = None,
        scheme: str | None = None,
        header_name: str | None = None,
        encoding: str | None = None,
        enabled: bool | None = None,
        secret: SealedSecret | None = None,
    ) -> None: ...

    async def delete(self, source_id: str) -> bool: ...

    async def lookup(self, source_id: str) -> tuple[StoredInboundSource, SealedSecret] | None:
        """(source, sealed secret) via `lookup.lookup_inbound_source`."""
        ...


class InboundVerifier(Protocol):
    """Verifies inbound webhook requests before ingestion (FR-INB-02)."""

    def verify(
        self,
        scheme: str,
        *,
        header_name: str | None,
        encoding: str | None,
        secret: bytes,
        headers: dict[str, str],
        raw_body: bytes,
        now: datetime,
    ) -> str | None:
        """Returns the sender message ID if present, else raises UnauthenticatedError."""
        ...


class SecretRepository(Protocol):
    async def add_version(self, endpoint_id: str, secret: SecretVersion) -> None: ...

    async def active_versions(self, endpoint_id: str, now: datetime) -> list[SecretVersion]:
        """Versions valid at `now`, oldest first."""
        ...

    async def latest_version(self, endpoint_id: str) -> int:
        """The highest version stored for the endpoint, 0 if none."""
        ...

    async def end_overlap(self, endpoint_id: str, until: datetime) -> None:
        """Versions valid past `until` end then; the start of a rotation (FR-SEC-02)."""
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

    async def queue_stats(self) -> tuple[dict[str, int], dict[str, int]]:
        """(jobs by status, endpoints by breaker state) across tenants (a lookup function)."""
        ...

    async def claim(
        self, tenant_id: str, worker_id: str, max_endpoints: int, per_endpoint_cap: int
    ) -> list[Lease]:
        """The only way a job becomes in_flight."""
        ...

    async def claim_job(self, tenant_id: str, job_id: str, worker_id: str) -> Lease | None:
        """Fenced claim of one queued job (NFR-SCAL-02 Kafka path); None if not claimable."""
        ...

    async def start_attempt(self, lease: Lease, worker_id: str) -> Started | None: ...

    async def renew(self, lease: Lease) -> bool: ...

    async def defer(self, lease: Lease, delay: timedelta) -> bool: ...

    async def finish_job(
        self, lease: Lease, decision: Decision, error_class: str | None
    ) -> bool: ...

    async def finish_attempt(self, lease: Lease, started: Started, outcome: Outcome) -> int: ...

    async def attempt_finished(self, lease: Lease, started: Started) -> bool: ...

    async def delivery_input(self, lease: Lease) -> DeliveryInput | None:
        """What one attempt sends while the lease holds, else None."""
        ...

    async def originals(self, message_id: str) -> dict[str, str]:
        """Each endpoint that got a job for the message, with its newest job (FR-LOG-03)."""
        ...

    async def add_replays(
        self,
        message_id: str,
        replay_of: dict[str, str],
        specs: list[JobSpec] | None = None,
    ) -> builtins.list[tuple[str, str]]:
        """A pending (or dead on transform_error) job per endpoint; (endpoint, new job)."""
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

    async def chore_tenants(self) -> builtins.list[str]:
        """Tenants with an open bulk replay or a due notice (a lookup function)."""
        ...

    async def purge_idempotency(self) -> int: ...

    async def unarchived_days_before(self, days: int) -> builtins.list[date]: ...

    async def export_day(self, archive_date: date) -> builtins.list[dict[str, object]]: ...

    async def mark_day_archived(
        self, archive_date: date, object_key: str, message_count: int, sha256_hex: str
    ) -> None: ...

    async def purge_retention(self, days: int, *, only_archived: bool = False) -> int: ...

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


class ObjectStorage(Protocol):
    """security/s3_client.py (FR-DST-02, FR-OPS-09): SigV4 pinned/SSRF-checked S3 client."""

    async def put_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
        body: bytes,
        metadata: dict[str, str],
    ) -> Outcome: ...

    async def head_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> int | None:
        """Content-Length if present (200), else None."""
        ...

    async def get_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> bytes | None: ...


class OutboxRepository(Protocol):
    async def pending_tenants(self, limit: int) -> builtins.list[str]: ...

    async def claim_batch(self, limit: int) -> builtins.list[OutboxEntry]: ...

    async def mark_published(self, seqs: builtins.list[int]) -> None: ...


class KafkaQueueBroker(Protocol):
    """integrations/kafka_client.py (NFR-SCAL-02): internal job dispatch queue."""

    async def publish(self, entries: Sequence[OutboxEntry]) -> None: ...


class KafkaDestinationClient(Protocol):
    """integrations/kafka_client.py (FR-DST-01): customer Kafka endpoint producer."""

    async def send(
        self,
        brokers: Sequence[str],
        *,
        topic: str,
        key: bytes,
        value: bytes,
        headers: dict[str, str],
        sasl_username: str | None = None,
        sasl_password: str | None = None,
        use_tls: bool = False,
    ) -> Outcome: ...


class DeliveryMetrics(Protocol):
    """observability/metrics.py (FR-OPS-04, NFR-OBS-01): bounded labels only."""

    def attempt(self, error_class: str | None, seconds: float | None, lag: float) -> None: ...

    def queue(self, depth: dict[str, int], breakers: dict[str, int]) -> None: ...


class Mailer(Protocol):
    async def send(self, to: Sequence[str], subject: str, body: str) -> None:
        """Send one plain-text email; raises on failure, so the caller retries (FR-END-06)."""
        ...


class RateLimiter(Protocol):
    async def hit(self, bucket: str, limit: int, window: int) -> int | None:
        """Count one request in `bucket`; None if within `limit` per `window` seconds, else the
        seconds until the window resets (Retry-After, FR-OPS-05)."""
        ...


class Signer(Protocol):
    """signature_header of security/signing.py (FR-DEL-01, FR-SEC-07, FR-SEC-08)."""

    def __call__(
        self,
        msg_id: str,
        timestamp: int,
        body: bytes,
        keys: Sequence[bytes],
        *,
        ed25519_seeds: Sequence[bytes] = (),
        mldsa65_seeds: Sequence[bytes] = (),
        endpoint_id: str = "",
    ) -> str: ...


class TraceSpan(Protocol):
    """Active span interface exposed to services/API without importing opentelemetry."""

    def set_attribute(self, key: str, value: str | int | bool) -> None: ...


class Tracer(Protocol):
    """observability/tracing.py (FR-OPS-08): propagates W3C traceparent and redacts secrets."""

    def span(
        self,
        name: str,
        attributes: dict[str, str | int | bool] | None = None,
        *,
        parent_traceparent: str | None = None,
    ) -> AbstractContextManager[TraceSpan]: ...

    def current_traceparent(self) -> str | None: ...


# security/signing.new_ed25519_key: (private seed, public key) for a v2a version (FR-SEC-07)
KeyPairFactory = Callable[[], tuple[bytes, bytes]]


class AuditLog(Protocol):
    async def append(self, event: AuditEvent) -> None:
        """Links the event into the tenant's hash chain (FR-OPS-01)."""
        ...

    async def list(self, limit: int, before: int | None) -> list[StoredAuditEvent]: ...

    async def chain(
        self, tenant_id: str, after: int, limit: int
    ) -> builtins.list[StoredAuditEvent]:
        """One tenant's events after ID `after`, oldest first (FR-OPS-02)."""
        ...

    async def head(self, tenant_id: str) -> bytes | None: ...


class InvitationRepository(Protocol):
    """Invitations and the tenant's member list (FR-AUTH-04)."""

    async def add(self, invitation: Invitation, token_hash: bytes, invited_by: str) -> None: ...

    async def list_open(self, now: datetime) -> builtins.list[Invitation]: ...

    async def lookup(self, token_hash: bytes) -> Invitation | None:
        """By token hash, before the tenant is known (a lookup function)."""
        ...

    async def accept(self, invitation_id: str) -> bool: ...

    async def revoke(self, invitation_id: str) -> bool: ...

    async def members(self) -> builtins.list[Member]: ...

    async def lock_members(self) -> dict[str, str]: ...

    async def set_role(self, user_id: str, role: str) -> None: ...

    async def remove(self, user_id: str) -> None: ...


class ReplayTaskRepository(Protocol):
    async def add(self, task: ReplayTask, created_by: str) -> None: ...

    async def get(self, task_id: str) -> ReplayTask | None: ...

    async def peek_page(self, limit: int) -> ReplayPage | None: ...

    async def run_page(
        self,
        limit: int,
        specs: dict[str, JobSpec] | None = None,
        expected_cursor: tuple[str, datetime | None, str | None] | None = None,
    ) -> int | None:
        """One page of the tenant's oldest open task (FR-LOG-04); None if none is open."""
        ...


class NoticeRepository(Protocol):
    async def fold(self, endpoint_id: str, *, disabled: bool = False, dead: int = 0) -> None: ...

    async def claim_due(self, limit: int, lease: timedelta) -> builtins.list[Notice]: ...

    async def sent(self, notice_id: int) -> None: ...

    async def failed(self, notice_id: int, retry_in: timedelta | None) -> None: ...

    async def recipients(self, tenant_id: str) -> builtins.list[str]: ...

    async def for_application(self, application_id: str) -> builtins.list[Notice]: ...


class PortalRepository(Protocol):
    async def add_link(
        self, link_id: str, application_id: str, token_hash: bytes, expires_at: datetime
    ) -> None: ...

    async def redeem(self, token_hash: bytes) -> tuple[str, str] | None: ...

    async def add_session(
        self,
        session_id: str,
        application_id: str,
        token_hash: bytes,
        csrf_hash: bytes,
        expires_at: datetime,
    ) -> None: ...

    async def lookup_session(self, token_hash: bytes) -> PortalSession | None: ...

    async def revoke_all(self, application_id: str) -> int: ...


class PasskeyRepository(Protocol):
    """Passkey credentials and single-use challenges (FR-AUTH-02)."""

    async def add_challenge(
        self, challenge_id: str, challenge: bytes, user_id: str | None, lifetime: timedelta
    ) -> None: ...

    async def take_challenge(self, challenge_id: str) -> tuple[bytes, str | None] | None: ...

    async def add(
        self, user_id: str, credential_id: bytes, public_key: bytes, sign_count: int
    ) -> None:
        """Raises ConflictError if the credential is already registered."""
        ...

    async def of_user(self, user_id: str) -> list[bytes]: ...

    async def get(self, credential_id: bytes) -> tuple[str, bytes, int] | None: ...

    async def used(self, credential_id: bytes, sign_count: int) -> None: ...


class Passkeys(Protocol):
    """WebAuthn ceremonies (security/webauthn.py); verify_* raise ValueError on failure."""

    def registration_options(
        self, user_id: str, email: str, existing: list[bytes]
    ) -> tuple[bytes, dict[str, Any]]: ...

    def verify_registration(
        self, credential: dict[str, Any], challenge: bytes
    ) -> tuple[bytes, bytes, int]: ...

    def authentication_options(self) -> tuple[bytes, dict[str, Any]]: ...

    def credential_id(self, credential: dict[str, Any]) -> bytes: ...

    def verify_authentication(
        self, credential: dict[str, Any], challenge: bytes, public_key: bytes, sign_count: int
    ) -> int: ...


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
    def passkeys(self) -> PasskeyRepository: ...

    @property
    def usage(self) -> UsageRepository: ...

    @property
    def inbound(self) -> InboundSourceRepository: ...

    @property
    def maintenance(self) -> MaintenanceRepository: ...

    @property
    def outbox(self) -> OutboxRepository: ...

    @property
    def invitations(self) -> InvitationRepository: ...

    @property
    def replay_tasks(self) -> ReplayTaskRepository: ...

    @property
    def notices(self) -> NoticeRepository: ...

    @property
    def portal(self) -> PortalRepository: ...


class UnitOfWork(Protocol):
    """Opens one transaction; commits when the block ends, rolls back if it raises.

    This is the only place the tenant or user context is set, from the authenticated
    principal (CLAUDE.md invariant).
    """

    def begin(
        self, *, tenant_id: str | None = None, user_id: str | None = None
    ) -> AbstractAsyncContextManager[Repositories]: ...

    def advisory_lock(self, name: str) -> AbstractAsyncContextManager[bool]:
        """Acquire a session-level PostgreSQL advisory lock for the duration of the block."""
        ...


class PasswordHasher(Protocol):
    """Argon2id (FR-AUTH-01). Both calls are slow on purpose; run them off the event loop."""

    def hash(self, password: str) -> str: ...

    def verify(self, password_hash: str, password: str) -> bool: ...


class SecretCipher(Protocol):
    """Envelope encryption of secrets (NFR-SEC-04); `context` is bound as associated data."""

    def has_cached_key(self) -> bool: ...

    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret: ...

    async def open(self, sealed: SealedSecret, context: bytes) -> bytes: ...


class KeyProvider(Protocol):
    """Wraps and unwraps data keys for envelope encryption (FR-SEC-06, NFR-SEC-04)."""

    key_id: str  # the master key new data keys are wrapped with

    async def wrap(self, data_key: bytes) -> bytes: ...

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes: ...
