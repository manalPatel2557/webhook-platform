"""Schemas for inbound webhook sources (FR-INB-01 to FR-INB-03)."""

from typing import Literal

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.endpoints import HEADER_NAME
from webhooks.domain.event_types import NAME

HeaderName = Field(default=None, pattern=f"^{HEADER_NAME.pattern}$")


class InboundSourceCreate(Request):
    name: str = Field(min_length=1, max_length=100)
    event_type: str = Field(max_length=100, pattern=f"^{NAME.pattern}$")
    scheme: Literal["standard_v1", "hmac_sha256"] = "standard_v1"
    header_name: str | None = HeaderName
    encoding: Literal["hex", "base64"] | None = None
    secret: str | None = Field(default=None, min_length=1, max_length=512)


class InboundSourcePatch(Request):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    event_type: str | None = Field(default=None, max_length=100, pattern=f"^{NAME.pattern}$")
    scheme: Literal["standard_v1", "hmac_sha256"] | None = None
    header_name: str | None = HeaderName
    encoding: Literal["hex", "base64"] | None = None
    enabled: bool | None = None
    secret: str | None = Field(default=None, min_length=1, max_length=512)


class InboundSourceOut(BaseModel):
    id: str
    application_id: str
    name: str
    event_type: str
    scheme: str
    header_name: str | None
    encoding: str | None
    enabled: bool
    ingest_url: str
    created_at: Timestamp
    updated_at: Timestamp


class InboundSourceCreatedOut(InboundSourceOut):
    """Returned only at creation: includes the verification secret once."""

    secret: str


class InboundSourcePage(BaseModel):
    data: list[InboundSourceOut]
    next_cursor: str | None
