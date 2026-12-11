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
