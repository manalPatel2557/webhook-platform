"""Routes 15-18: event types (FR-APP-02)."""

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.event_types import NAME

Description = Field(default=None, max_length=500)


class EventTypeCreate(Request):
    name: str = Field(max_length=100, pattern=f"^{NAME.pattern}$")  # for example invoice.paid
    description: str | None = Description


class EventTypePatch(Request):
    """Only the description can change; null removes it."""

    description: str | None = Description


class EventTypeOut(BaseModel):
    name: str
    description: str | None
    archived_at: Timestamp | None
    created_at: Timestamp


class EventTypePage(BaseModel):
    data: list[EventTypeOut]
    next_cursor: str | None
