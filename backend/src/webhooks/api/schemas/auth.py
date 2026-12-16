"""Routes 1-4: register, log in, log out, me (FR-AUTH-01, C.8.6)."""

from typing import Any

from pydantic import BaseModel, Field, field_validator

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.accounts import normalise_email


class _Credentials(Request):
    email: str = Field(max_length=254, json_schema_extra={"format": "email"})
    password: str = Field(max_length=128)  # bounds the Argon2 work one request can cause

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalise_email(value)


class RegisterRequest(_Credentials):
    password: str = Field(min_length=12, max_length=128)  # route 1
    tenant_name: str = Field(min_length=1, max_length=100)


class LoginRequest(_Credentials):
    pass


class UserOut(BaseModel):
    id: str
    email: str


class TenantOut(BaseModel):
    id: str
    name: str


class MembershipOut(BaseModel):
    tenant_id: str
    tenant_name: str
    role: str


class RegisterResponse(BaseModel):
    user: UserOut
    tenant: TenantOut
    session_token: str  # the 15-minute access token (FR-AUTH-03)
    expires_at: Timestamp
    refresh_token: str
    refresh_expires_at: Timestamp


class LoginResponse(BaseModel):
    session_token: str
    expires_at: Timestamp
    refresh_token: str
    refresh_expires_at: Timestamp
    memberships: list[MembershipOut]


class RefreshRequest(Request):
    refresh_token: str = Field(max_length=100)


class RefreshResponse(BaseModel):
    session_token: str
    expires_at: Timestamp
    refresh_token: str
    refresh_expires_at: Timestamp


class MeResponse(BaseModel):
    user: UserOut
    memberships: list[MembershipOut]


class PasskeyOptions(BaseModel):
    """Pass `options` to navigator.credentials.create() or .get() (FR-AUTH-02)."""

    challenge_id: str
    options: dict[str, Any]


class PasskeyCredential(Request):
    challenge_id: str = Field(max_length=40)
    credential: dict[str, Any]  # the browser's PublicKeyCredential as JSON
