"""Register, log in, authenticate, log out (FR-AUTH-01, DB-14, design C.8.2).

Session tokens are `whs_` + 32 random bytes in base64url. Only their SHA-256 is stored, so a
database leak reveals no usable token. An unknown email still costs one Argon2 verification
against a dummy hash, so a login cannot reveal whether an email is registered by its timing.
"""

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime

from webhooks.core.clock import Clock
from webhooks.core.errors import (
    InvalidCredentialsError,
    NotAMemberError,
    UnauthenticatedError,
)
from webhooks.core.ids import new_id
from webhooks.domain.accounts import (
    SESSION_LIFETIME,
    SESSION_PREFIX,
    Membership,
    Principal,
    TenantMember,
    User,
    normalise_email,
)
from webhooks.domain.api_keys import SCOPES, parse_key
from webhooks.domain.ports import PasswordHasher, Repositories, UnitOfWork


@dataclass(frozen=True)
class NewSession:
    token: str  # shown to the caller once, never stored
    expires_at: datetime


@dataclass(frozen=True)
class Registration:
    user: User
    tenant_id: str
    tenant_name: str
    session: NewSession


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class AuthService:
    def __init__(self, uow: UnitOfWork, hasher: PasswordHasher, clock: Clock) -> None:
        self._uow = uow
        self._hasher = hasher
        self._clock = clock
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
            raise InvalidCredentialsError("Email or password is wrong.")
        async with self._uow.begin(user_id=user.id) as repos:
            session = await self._new_session(repos, user.id)
            memberships = await repos.memberships.list_for_user(user.id)
        return session, memberships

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
        # shortcut: owners get every scope and other roles read-only; V1.1 brings the role
        # matrix of RB-1.3 section 6 (FR-AUTH-04)
        scopes = SCOPES if member.role == "owner" else {s for s in SCOPES if s.endswith(":read")}
        return Principal(member.tenant_id, "user", member.user_id, frozenset(scopes))

    async def _new_session(self, repos: Repositories, user_id: str) -> NewSession:
        token = SESSION_PREFIX + secrets.token_urlsafe(32)
        expires_at = self._clock.now() + SESSION_LIFETIME
        await repos.sessions.add(user_id, hash_token(token), expires_at)
        return NewSession(token, expires_at)
