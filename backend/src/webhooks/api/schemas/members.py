"""Members and invitations (FR-AUTH-04)."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.accounts import normalise_email

Role = Literal["owner", "admin", "developer", "viewer"]


class InvitationCreate(Request):
    email: str = Field(max_length=254, json_schema_extra={"format": "email"})
    role: Role

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalise_email(value)


class InvitationOut(BaseModel):
    id: str
    email: str
    role: str
    expires_at: Timestamp


class InvitationCreated(InvitationOut):
    token: str  # whi_...: shown once; the invitee accepts it with their own session


class InvitationList(BaseModel):
    data: list[InvitationOut]


class InvitationAccept(Request):
    token: str = Field(max_length=100)


class MemberOut(BaseModel):
    user_id: str
    email: str
    role: str


class MemberList(BaseModel):
    data: list[MemberOut]


class MemberPatch(Request):
    role: Role


class Joined(BaseModel):
    tenant_id: str
    role: str
