"""Route 27: send a message (FR-ING-01, FR-ING-06, C.8.7)."""

from typing import Any

from pydantic import BaseModel, Field

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.event_types import NAME


class MessageCreate(Request):
    event_type: str = Field(max_length=100, pattern=f"^{NAME.pattern}$")  # for example invoice.paid
    data: dict[str, Any]  # must be a JSON object; sent to receivers with the sender's exact digits


class MessageAccepted(BaseModel):
    id: str
    event_type: str
    created_at: Timestamp
    endpoints_matched: int
