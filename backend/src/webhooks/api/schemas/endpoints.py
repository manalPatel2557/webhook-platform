"""Routes 19-26: endpoints (FR-END-01 to 03) and their signing secrets (FR-SEC-01)."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.endpoints import MAX_URL_LENGTH
from webhooks.domain.subscriptions import FILTER, is_valid_pattern


def _pattern(value: str) -> str:
    if not is_valid_pattern(value):
        raise PydanticCustomError(
            "invalid_filter", "Use an event type, a prefix ending in .*, or *."
        )
    return value


# the pattern documents the check in the contract; the validator keeps the invalid_filter code
Filter = Annotated[
    str, AfterValidator(_pattern), Field(json_schema_extra={"pattern": f"^(?:{FILTER.pattern})$"})
]
Filters = Annotated[list[Filter], Field(min_length=1, max_length=50)]
Url = Annotated[str, Field(max_length=MAX_URL_LENGTH)]  # the full checks run in the service
Description = Annotated[str | None, Field(default=None, max_length=255)]


def _unique(filters: list[str] | None) -> list[str] | None:
    return sorted(set(filters)) if filters is not None else None


class EndpointCreate(Request):
    url: Url
    description: Description = None
    filters: Filters  # for example ["invoice.*"]; ["*"] subscribes to every type

    _filters = field_validator("filters")(_unique)


class EndpointPatch(Request):
    """Fields left out keep their value; `filters` replaces the list; a new URL is re-checked."""

    url: Url | None = None
    description: Description = None
    filters: Filters | None = None

    _filters = field_validator("filters")(_unique)


class SigningOut(BaseModel):
    version: int
    scheme: str
    valid_until: Timestamp | None


class EndpointOut(BaseModel):
    id: str
    application_id: str
    url: str
    description: str | None
    filters: list[str]
    enabled: bool
    disabled_reason: str | None
    disabled_at: Timestamp | None
    last_success_at: Timestamp | None
    throttled_until: Timestamp | None
    created_at: Timestamp
    updated_at: Timestamp
    signing: list[SigningOut]  # versions only; route 26 reveals the secrets


class EndpointPage(BaseModel):
    data: list[EndpointOut]
    next_cursor: str | None


class SecretOut(BaseModel):
    version: int
    scheme: str
    secret: str  # whsec_ + standard Base64 of the 32 bytes
    valid_until: Timestamp | None


class SecretReveal(BaseModel):
    data: list[SecretOut]
