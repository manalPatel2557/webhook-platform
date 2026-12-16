"""Register, log in, refresh, authenticate, log out (FR-AUTH-01, FR-AUTH-03, DB-14, C.8.2).

Access tokens (`whs_`) live 15 minutes; each comes with a refresh token (`whr_`) of the same
family. Using a refresh token rotates it; using one twice revokes the family (FR-AUTH-03).
Tokens are 32 random bytes in base64url. Only their SHA-256 is stored, so a
database leak reveals no usable token. An unknown email still costs one Argon2 verification
against a dummy hash, so a login cannot reveal whether an email is registered by its timing.

Passkeys (FR-AUTH-02): a signed-in user registers one; anyone may then log in with it. Each
ceremony has a server-side challenge that lives 5 minutes and is deleted on first use.
"""

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    BadRequestError,
    InvalidCredentialsError,
    NotAMemberError,
    UnauthenticatedError,
)
from webhooks.core.ids import new_id
from webhooks.domain.accounts import (
    REFRESH_LIFETIME,
    REFRESH_PREFIX,
    SESSION_LIFETIME,
    SESSION_PREFIX,
    Membership,
    Principal,
    TenantMember,
    User,
    normalise_email,
)
from webhooks.domain.api_keys import SCOPES, parse_key
from webhooks.domain.audit import AuditEvent
from webhooks.domain.ports import Passkeys, PasswordHasher, Repositories, UnitOfWork

CHALLENGE_LIFETIME = timedelta(minutes=5)


@dataclass(frozen=True)
class NewSession:
    token: str  # shown to the caller once, never stored
    expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime


@dataclass(frozen=True)
class Registration:
    user: User
    tenant_id: str
    tenant_name: str
    session: NewSession


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class AuthService:
    def __init__(
        self,
        uow: UnitOfWork,
        hasher: PasswordHasher,
        clock: Clock,
        passkeys: Passkeys | None = None,
    ) -> None:
        self._uow = uow
        self._hasher = hasher
        self._clock = clock
        self._passkeys = passkeys
        self._dummy_hash = hasher.hash(secrets.token_urlsafe(16))

    async def register(self, email: str, password: str, tenant_name: str) -> Registration:
        password_hash = await asyncio.to_thread(self._hasher.hash, password)
        user = User(new_id("usr"), normalise_email(email), password_hash)
        tenant_id = new_id("ten")
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await repos.tenants.add(tenant_id, tenant_name)
            await repos.users.add(user)  # ConflictError if the email is taken
            await repos.memberships.add(tenant_id, user.id, "owner")
            session = await self._new_session(repos, user.id)
        return Registration(user, tenant_id, tenant_name, session)

    async def login(self, email: str, password: str) -> tuple[NewSession, list[Membership]]:
        async with self._uow.begin() as repos:
            user = await repos.users.get_by_email(normalise_email(email))
        stored = user.password_hash if user else self._dummy_hash
        matches = await asyncio.to_thread(self._hasher.verify, stored, password)
        if user is None or not matches:
            if user is not None:
                await self._audit_login(user.id, "user.login_failed")
            raise InvalidCredentialsError("Email or password is wrong.")
        async with self._uow.begin(user_id=user.id) as repos:
            session = await self._new_session(repos, user.id)
            memberships = await repos.memberships.list_for_user(user.id)
        await self._audit_login(user.id, "user.login")
        return session, memberships

    async def refresh(self, refresh_token: str) -> NewSession:
        """A new access and refresh token of the same family; the old refresh token is used."""
        if not refresh_token.startswith(REFRESH_PREFIX):
            raise UnauthenticatedError("Refresh token is missing or malformed.")
        async with self._uow.begin() as repos:
            used = await repos.sessions.use_refresh(hash_token(refresh_token))
        if used is None:
            raise UnauthenticatedError("Refresh token is unknown or expired.")
        user_id, family, outcome = used
        if outcome != "ok":  # the family is already revoked (committed above)
            raise UnauthenticatedError("Refresh token was already used; sign in again.")
        async with self._uow.begin() as repos:
            return await self._new_session(repos, user_id, family)

    def _webauthn(self) -> Passkeys:
        if self._passkeys is None:
            raise BadRequestError("Passkeys are not configured (WEBHOOK_PUBLIC_URL).")
        return self._passkeys

    async def passkey_registration(self, user_id: str) -> tuple[str, dict[str, Any]]:
        """Challenge ID and the browser's creation options, for a signed-in user."""
        webauthn = self._webauthn()
        async with self._uow.begin(user_id=user_id) as repos:
            user = await repos.users.get(user_id)
            if user is None:
                raise UnauthenticatedError("User no longer exists.")
            existing = await repos.passkeys.of_user(user_id)
            challenge, options = webauthn.registration_options(user.id, user.email, existing)
            challenge_id = new_id("pkc")
            await repos.passkeys.add_challenge(challenge_id, challenge, user_id, CHALLENGE_LIFETIME)
        return challenge_id, options

    async def register_passkey(
        self, user_id: str, challenge_id: str, credential: dict[str, Any]
    ) -> None:
        webauthn = self._webauthn()
        async with self._uow.begin(user_id=user_id) as repos:
            taken = await repos.passkeys.take_challenge(challenge_id)
        if taken is None or taken[1] != user_id:
            raise BadRequestError("The passkey challenge is unknown or expired.")
        try:
            credential_id, public_key, count = webauthn.verify_registration(credential, taken[0])
        except ValueError as exc:
            raise BadRequestError("The passkey could not be verified.") from exc
        async with self._uow.begin(user_id=user_id) as repos:
            await repos.passkeys.add(user_id, credential_id, public_key, count)
        await self._audit_login(user_id, "user.passkey_added")

    async def passkey_login_options(self) -> tuple[str, dict[str, Any]]:
        challenge, options = self._webauthn().authentication_options()
        challenge_id = new_id("pkc")
        async with self._uow.begin() as repos:
            await repos.passkeys.add_challenge(challenge_id, challenge, None, CHALLENGE_LIFETIME)
        return challenge_id, options

    async def passkey_login(
        self, challenge_id: str, credential: dict[str, Any]
    ) -> tuple[NewSession, list[Membership]]:
        webauthn = self._webauthn()
        failed = InvalidCredentialsError("The passkey was not accepted.")
        try:
            credential_id = webauthn.credential_id(credential)
        except ValueError as exc:
            raise failed from exc
        async with self._uow.begin() as repos:  # used up even if the assertion fails
            taken = await repos.passkeys.take_challenge(challenge_id)
        if taken is None:
            raise failed
        async with self._uow.begin() as repos:
            stored = await repos.passkeys.get(credential_id)
            if stored is None:
                raise failed
            user_id, public_key, count = stored
            try:
                new_count = webauthn.verify_authentication(credential, taken[0], public_key, count)
            except ValueError as exc:
                raise failed from exc
            await repos.passkeys.used(credential_id, new_count)
        async with self._uow.begin(user_id=user_id) as repos:
            session = await self._new_session(repos, user_id)
            memberships = await repos.memberships.list_for_user(user_id)
        await self._audit_login(user_id, "user.login")
        return session, memberships

    async def _audit_login(self, user_id: str, action: str) -> None:
        """FR-OPS-01: written to every tenant the user belongs to (logins have no tenant)."""
        async with self._uow.begin(user_id=user_id) as repos:
            tenants = [m.tenant_id for m in await repos.memberships.list_for_user(user_id)]
        for tenant_id in tenants:
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                await repos.audit.append(
                    AuditEvent(tenant_id, "user", user_id, action, "user", user_id)
                )

    async def authenticate(self, token: str) -> str:
        """The user ID behind a valid session token, else UnauthenticatedError."""
        if not token.startswith(SESSION_PREFIX):
            raise UnauthenticatedError("Session token is missing or malformed.")
        async with self._uow.begin() as repos:
            stored = await repos.sessions.lookup(hash_token(token))
        if stored is None or not stored.is_valid(self._clock.now()):
            raise UnauthenticatedError("Session is unknown, expired or revoked.")
        return stored.user_id

    async def logout(self, token: str) -> None:
        async with self._uow.begin() as repos:
            await repos.sessions.revoke(hash_token(token))

    async def me(self, user_id: str) -> tuple[User, list[Membership]]:
        async with self._uow.begin(user_id=user_id) as repos:
            user = await repos.users.get(user_id)
            memberships = await repos.memberships.list_for_user(user_id)
        if user is None:
            raise UnauthenticatedError("User no longer exists.")
        return user, memberships

    async def member(self, user_id: str, tenant_id: str) -> TenantMember:
        """Resolve X-Tenant-Id: the user must be a member of that tenant, and it must be active."""
        async with self._uow.begin(tenant_id=tenant_id, user_id=user_id) as repos:
            role = await repos.memberships.role_of(user_id, tenant_id)
        if role is None:
            raise NotAMemberError("You are not a member of this tenant.")
        return TenantMember(user_id, tenant_id, role)

    async def authenticate_key(self, token: str) -> Principal:
        """The tenant and scopes of a valid, unrevoked API key of an active tenant (C.8.2)."""
        parsed = parse_key(token)
        if parsed is None:
            raise UnauthenticatedError("API key is malformed.")
        key_id, secret = parsed
        async with self._uow.begin() as repos:
            stored = await repos.api_keys.lookup(key_id)
        given = hashlib.sha256(secret.encode()).digest()
        if stored is None or not hmac.compare_digest(stored.secret_hash, given):
            raise UnauthenticatedError("API key is unknown or revoked.")
        async with self._uow.begin(tenant_id=stored.tenant_id) as repos:
            tenant = await repos.tenants.get(stored.tenant_id)
            if stored.revoked_at is not None or tenant is None or tenant.status != "active":
                raise UnauthenticatedError("API key is unknown or revoked.")  # DB-17
            await repos.api_keys.touch_last_used(key_id)
        return Principal(stored.tenant_id, "api_key", key_id, frozenset(stored.scopes))

    @staticmethod
    def principal_of(member: TenantMember) -> Principal:
        """The role matrix of RB-1.3 section 6 as scopes: owners, admins and developers may
        do everything a key can (developers reveal secrets, D3, FR-SEC-03); viewers only
        read. Member management, the audit log and tenant settings check the role itself."""
        if member.role == "viewer":
            scopes = frozenset(s for s in SCOPES if s.endswith(":read"))
        else:
            scopes = SCOPES
        return Principal(member.tenant_id, "user", member.user_id, scopes)

    async def _new_session(
        self, repos: Repositories, user_id: str, family: str | None = None
    ) -> NewSession:
        family = family or new_id("fam")
        token = SESSION_PREFIX + secrets.token_urlsafe(32)
        refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
        now = self._clock.now()
        await repos.sessions.add(user_id, hash_token(token), now + SESSION_LIFETIME, family)
        await repos.sessions.add_refresh(
            user_id, family, hash_token(refresh), now + REFRESH_LIFETIME
        )
        return NewSession(token, now + SESSION_LIFETIME, refresh, now + REFRESH_LIFETIME)
