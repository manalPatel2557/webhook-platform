"""Routes 10-14: applications (FR-APP-01)."""

from pydantic import BaseModel, Field, field_validator

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.applications import APP_PREFIX

ExternalId = Field(default=None, min_length=1, max_length=100)


def _not_an_app_id(value: str | None) -> str | None:
    if value is not None and value.startswith(APP_PREFIX):
        raise ValueError(f"must not start with {APP_PREFIX}")  # keeps {app} unambiguous
    return value


class AppCreate(Request):
    name: str = Field(min_length=1, max_length=100)
    external_id: str | None = ExternalId

    _external_id = field_validator("external_id")(_not_an_app_id)


class AppPatch(Request):
    """Fields left out keep their value; `"external_id": null` removes the external ID."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    external_id: str | None = ExternalId

    _external_id = field_validator("external_id")(_not_an_app_id)


class AppOut(BaseModel):
    id: str
    name: str
    external_id: str | None
    created_at: Timestamp
    updated_at: Timestamp


class AppPage(BaseModel):
    data: list[AppOut]
    next_cursor: str | None
