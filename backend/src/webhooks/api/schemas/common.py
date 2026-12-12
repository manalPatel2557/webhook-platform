"""Shared field types (design C.8.1)."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer


def _rfc3339(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# RFC 3339 in UTC with a Z suffix and millisecond precision: 2026-12-10T13:05:09.123Z
Timestamp = Annotated[datetime, PlainSerializer(_rfc3339, return_type=str)]


class Request(BaseModel):
    """Base for request bodies: unknown fields are rejected, never ignored (C.8.1)."""

    model_config = ConfigDict(extra="forbid")


class ErrorDetail(BaseModel):
    field: str
    code: str
    message: str


class ErrorBody(BaseModel):
    code: str  # a code from C.8.3, for example not_found
    message: str
    request_id: str | None
    details: list[ErrorDetail] | None = None


class ErrorOut(BaseModel):
    """The one error shape (FR-API-01, C.8.3), documented for every 4xx and 5xx."""

    error: ErrorBody
