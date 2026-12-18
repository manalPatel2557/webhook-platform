"""UnitOfWork over SQLAlchemy (design C.3, C.5.4).

`begin` opens one transaction and sets the tenant and user context with
`set_config(..., true)`, which ends with the transaction, so a pooled connection never
carries one request's tenant into the next.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from webhooks.core.errors import TransientDatabaseError
from webhooks.db.repositories.api_keys import SqlApiKeyRepository
from webhooks.db.repositories.applications import SqlApplicationRepository
from webhooks.db.repositories.audit import SqlAuditLog
from webhooks.db.repositories.endpoints import SqlEndpointRepository
from webhooks.db.repositories.event_types import SqlEventTypeRepository
from webhooks.db.repositories.inbound import SqlInboundSourceRepository
from webhooks.db.repositories.invitations import SqlInvitationRepository
from webhooks.db.repositories.jobs import SqlJobRepository
from webhooks.db.repositories.logs import SqlLogRepository
from webhooks.db.repositories.maintenance import SqlMaintenanceRepository
from webhooks.db.repositories.memberships import SqlMembershipRepository
from webhooks.db.repositories.messages import SqlIngestionRepository
from webhooks.db.repositories.notices import SqlNoticeRepository
from webhooks.db.repositories.outbox import SqlOutboxRepository
from webhooks.db.repositories.passkeys import SqlPasskeyRepository
from webhooks.db.repositories.portal import SqlPortalRepository
from webhooks.db.repositories.replay_tasks import SqlReplayTaskRepository
from webhooks.db.repositories.secrets import SqlSecretRepository
from webhooks.db.repositories.sessions import SqlSessionRepository
from webhooks.db.repositories.tenants import SqlTenantRepository
from webhooks.db.repositories.usage import SqlUsageRepository
from webhooks.db.repositories.users import SqlUserRepository


class SqlRepositories:
    def __init__(self, conn: AsyncConnection) -> None:
        self.tenants = SqlTenantRepository(conn)
        self.users = SqlUserRepository(conn)
        self.memberships = SqlMembershipRepository(conn)
        self.sessions = SqlSessionRepository(conn)
        self.api_keys = SqlApiKeyRepository(conn)
        self.audit = SqlAuditLog(conn)
        self.applications = SqlApplicationRepository(conn)
        self.event_types = SqlEventTypeRepository(conn)
        self.endpoints = SqlEndpointRepository(conn)
        self.secrets = SqlSecretRepository(conn)
        self.ingestion = SqlIngestionRepository(conn)
        self.jobs = SqlJobRepository(conn)
        self.logs = SqlLogRepository(conn)
        self.maintenance = SqlMaintenanceRepository(conn)
        self.invitations = SqlInvitationRepository(conn)
        self.replay_tasks = SqlReplayTaskRepository(conn)
        self.notices = SqlNoticeRepository(conn)
        self.outbox = SqlOutboxRepository(conn)
        self.portal = SqlPortalRepository(conn)
        self.passkeys = SqlPasskeyRepository(conn)
        self.usage = SqlUsageRepository(conn)
        self.inbound = SqlInboundSourceRepository(conn)


def pooled_engine(url: str, connect_args: dict[str, object]) -> AsyncEngine:
    """The engine of one API or worker process: at most 10 connections, all of them kept.

    SQLAlchemy's default keeps 5 and closes the other 10 after each use, so under load most
    requests paid for a new connection and its TLS handshake (NFR-PERF-05).
    """
    return create_async_engine(url, connect_args=connect_args, pool_size=10, max_overflow=0)


# deadlock_detected, lock_not_available (lock_timeout): C.5.6 retries the transaction
_RETRYABLE = {"40P01", "55P03"}


def _transient(error: DBAPIError) -> bool:
    return error.connection_invalidated or getattr(error.orig, "sqlstate", None) in _RETRYABLE


class SqlUnitOfWork:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    @asynccontextmanager
    async def begin(
        self, *, tenant_id: str | None = None, user_id: str | None = None
    ) -> AsyncIterator[SqlRepositories]:
        try:
            async with self._engine.begin() as conn:  # commits on success, rolls back on error
                if tenant_id is not None:
                    await conn.execute(
                        text("SELECT set_config('app.tenant_id', :v, true)"), {"v": tenant_id}
                    )
                if user_id is not None:
                    await conn.execute(
                        text("SELECT set_config('app.user_id', :v, true)"), {"v": user_id}
                    )
                yield SqlRepositories(conn)
        except DBAPIError as error:
            if _transient(error):
                raise TransientDatabaseError(
                    "The transaction was rolled back; retry it."
                ) from error
            raise

    @asynccontextmanager
    async def advisory_lock(self, name: str) -> AsyncIterator[bool]:
        """Hold a non-blocking session-level advisory lock on one pinned connection."""
        # AUTOCOMMIT: the session-level lock must not keep a transaction open (FR-DEL-14)
        async with self._engine.connect() as raw:
            conn = await raw.execution_options(isolation_level="AUTOCOMMIT")
            acquired = bool(
                await conn.scalar(
                    text("SELECT pg_try_advisory_lock(hashtext(:key))"), {"key": name}
                )
            )
            try:
                yield acquired
            finally:
                if acquired:
                    await conn.execute(
                        text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": name}
                    )
