"""Routes 7-9: API keys (FR-KEY-01 to 03)."""

from pydantic import BaseModel, Field, JsonValue, field_validator

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.api_keys import SCOPES

_KNOWN: list[JsonValue] = [*sorted(SCOPES)]  # documents the scopes the validator accepts


class ApiKeyCreate(Request):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = Field(min_length=1, json_schema_extra={"items": {"enum": _KNOWN}})

    @field_validator("scopes")
    @classmethod
    def _known_scopes(cls, scopes: list[str]) -> list[str]:
        unknown = sorted(set(scopes) - SCOPES)
        if unknown:
            raise ValueError(f"unknown scopes: {', '.join(unknown)}")
        return sorted(set(scopes))


class ApiKeyOut(BaseModel):
    id: str
    name: str
    prefix: str  # whk_<key id>: enough to recognise a key, never the secret (FR-KEY-02)
    scopes: list[str]
    created_at: Timestamp
    last_used_at: Timestamp | None
    revoked_at: Timestamp | None


class ApiKeyCreated(ApiKeyOut):
    key: str  # the full key, shown this once (FR-KEY-01)


class ApiKeyPage(BaseModel):
    data: list[ApiKeyOut]
    next_cursor: str | None  # C.8.4 page shape
