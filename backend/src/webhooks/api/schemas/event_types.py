"""Routes 15-18: event types (FR-APP-02)."""

from typing import Any

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.event_types import NAME

Description = Field(default=None, max_length=500)


class EventTypeCreate(Request):
    name: str = Field(max_length=100, pattern=f"^{NAME.pattern}$")  # for example invoice.paid
    description: str | None = Description
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")  # FR-APP-03


class EventTypePatch(Request):
    """Fields left out keep their value; null removes the description or the schema."""

    description: str | None = Description
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")


class EventTypeOut(BaseModel):
    name: str
    description: str | None
    archived_at: Timestamp | None
    created_at: Timestamp
    schema_: dict[str, Any] | None = Field(serialization_alias="schema")


class EventTypePage(BaseModel):
    data: list[EventTypeOut]
    next_cursor: str | None
