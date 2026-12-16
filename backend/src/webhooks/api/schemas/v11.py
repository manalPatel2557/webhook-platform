"""Bodies of the V1.1 routes: bulk replay (FR-LOG-04), audit events (FR-OPS-01), portal
(FR-POR-01 to 03, FR-END-06)."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp


class EndpointReplay(Request):
    since: AwareDatetime
    statuses: list[Literal["dead", "cancelled"]] | None = Field(default=None, min_length=1)


class ReplayTaskOut(BaseModel):
    id: str
    endpoint_id: str
    since: Timestamp
    statuses: list[str]
    status: str
    replayed: int
    created_at: Timestamp
    finished_at: Timestamp | None


class AuditEventOut(BaseModel):
    id: int
    occurred_at: Timestamp
    actor_type: str
    actor_id: str | None
    action: str
    target_type: str | None
    target_id: str | None
    request_id: str | None
    hash: str | None  # hex of the chain link (FR-OPS-01)


class AuditEventPage(BaseModel):
    data: list[AuditEventOut]
    next_before: int | None


class PortalLinkOut(BaseModel):
    url: str  # GET /portal/redeem?token=...: for the intended customer only (FR-POR-01)
    token: str
    application_id: str
    expires_in: int  # seconds


class PortalSessionOut(BaseModel):
    application_id: str
    external_id: str | None


class NoticeOut(BaseModel):
    endpoint_id: str
    disabled: bool
    dead_jobs: int
    first_at: Timestamp
    last_at: Timestamp
    sent_at: Timestamp | None


class NoticeList(BaseModel):
    data: list[NoticeOut]
