"""Create, list and revoke API keys (routes 7-9, FR-KEY-01 to 03).

Keys can be managed only with a user session, never with another key (C.8.2), so a leaked
key cannot mint keys or widen its own scopes. Creation and revocation are audited.
"""

import hashlib
import secrets

from webhooks.core.clock import Clock
from webhooks.core.errors import ForbiddenError, NotFoundError
from webhooks.core.ids import new_id
from webhooks.domain.accounts import TenantMember
from webhooks.domain.api_keys import ApiKey, format_key
from webhooks.domain.audit import AuditEvent
from webhooks.domain.ports import After, UnitOfWork


class ApiKeyService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def create(
        self, member: TenantMember, name: str, scopes: list[str], request_id: str | None
    ) -> tuple[ApiKey, str]:
        """Returns the key record and the full key, which is never shown again."""
        _not_viewer(member)
        key = ApiKey(new_id("key"), name, scopes, self._clock.now(), None, None)
        secret = secrets.token_urlsafe(32)  # 256 bits (FR-KEY-01)
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            await repos.api_keys.add(
                key, hashlib.sha256(secret.encode()).digest(), member.user_id, member.tenant_id
            )
            await repos.audit.append(self._event(member, "api_key.created", key.id, request_id))
        return key, format_key(key.id, secret)

    async def list(self, member: TenantMember, limit: int, after: After) -> list[ApiKey]:
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            return await repos.api_keys.list(limit, after)

    async def revoke(self, member: TenantMember, key_id: str, request_id: str | None) -> None:
        _not_viewer(member)
        async with self._uow.begin(tenant_id=member.tenant_id) as repos:
            revoked = await repos.api_keys.revoke(key_id)
            if revoked is None:
                raise NotFoundError("API key not found.")
            if revoked:  # revoking twice is harmless and audited once
                await repos.audit.append(self._event(member, "api_key.revoked", key_id, request_id))

    @staticmethod
    def _event(
        member: TenantMember, action: str, key_id: str, request_id: str | None
    ) -> AuditEvent:
        return AuditEvent(
            member.tenant_id, "user", member.user_id, action, "api_key", key_id, request_id
        )


def _not_viewer(member: TenantMember) -> None:
    if member.role == "viewer":  # RB-1.3 section 6 (FR-AUTH-04)
        raise ForbiddenError("Viewers cannot create or revoke API keys.")
