"""Routes 5-6 and 34: tenant settings (FR-LOG-02) and deletion (DB-17)."""

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp


class TenantOut(BaseModel):
    id: str
    name: str
    status: str
    response_capture: bool  # FR-LOG-02: response excerpts are stored only when on
    created_at: Timestamp
    encrypt_payloads: bool  # FR-SEC-05: new message bodies are stored sealed when on


class TenantPatch(Request):
    """Fields left out keep their value."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    response_capture: bool | None = None
    encrypt_payloads: bool | None = None  # applies to messages sent after the change


class TenantDeletion(BaseModel):
    """Route 34: the request is accepted; rows go within 7 days (DR-12)."""

    deletion_requested_at: Timestamp
