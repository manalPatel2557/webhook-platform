"""Routes 19-26: endpoints (FR-END-01 to 03) and their signing secrets (FR-SEC-01)."""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Discriminator, Field, Tag, field_validator
from pydantic_core import PydanticCustomError

from webhooks.api.schemas.common import Request, Timestamp
from webhooks.domain.endpoints import (
    HEADER_NAME,
    HEADER_VALUE,
    MAX_HEADERS,
    MAX_URL_LENGTH,
    is_reserved_header,
)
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
MaxInFlight = Annotated[int, Field(ge=1, le=100)]  # concurrent requests (FR-DEL-08)
RateLimit = Annotated[int | None, Field(default=None, ge=1, le=1000)]  # per second (FR-END-04)


def _headers(headers: dict[str, str] | None) -> dict[str, str] | None:
    """Names are case-insensitive: stored lowercase, so two spellings cannot both be sent."""
    if headers is None:
        return None
    lowered = {name.lower(): value for name, value in headers.items()}
    if len(lowered) != len(headers):
        raise PydanticCustomError("duplicate_header", "A header name appears twice.")
    if any(is_reserved_header(name) for name in lowered):
        raise PydanticCustomError(
            "reserved_header", "Content-Type, Host, User-Agent and webhook-* are set by us."
        )
    return lowered


HeaderName = Annotated[str, Field(pattern=f"^{HEADER_NAME.pattern}$")]
HeaderValue = Annotated[str, Field(pattern=f"^{HEADER_VALUE.pattern}$")]
# FR-END-08: stored sealed, shown masked; null (on PATCH) removes them all
# max_length sits on the dict, not the union: outside it, pydantic applies it to null too (500)
Headers = Annotated[
    Annotated[dict[HeaderName, HeaderValue], Field(max_length=MAX_HEADERS)] | None,
    AfterValidator(_headers),
    Field(default=None),
]


def _unique(filters: list[str] | None) -> list[str] | None:
    return sorted(set(filters)) if filters is not None else None


class S3DestinationIn(Request):
    bucket: Annotated[str, Field(min_length=1, max_length=63)]
    region: Annotated[str, Field(min_length=1, max_length=64)] = "us-east-1"
    prefix: Annotated[str, Field(max_length=256)] = ""
    access_key_id: Annotated[str, Field(min_length=1, max_length=128)]
    secret_access_key: Annotated[str, Field(min_length=1, max_length=256)]


class HttpEndpointCreate(Request):
    kind: Literal["http"] = "http"
    url: Url
    description: Description = None
    filters: Filters  # for example ["invoice.*"]; ["*"] subscribes to every type
    max_in_flight: MaxInFlight = 10
    rate_limit: RateLimit = None
    headers: Headers = None
    ordered: bool = False  # FR-DEL-15: serialise deliveries per ordering key
    transform: dict[str, Any] | None = None  # FR-TRN-01: declarative JSON template

    _filters = field_validator("filters")(_unique)


Broker = Annotated[str, Field(min_length=1, max_length=255)]


class KafkaDestinationIn(Request):
    brokers: Annotated[list[Broker], Field(min_length=1, max_length=10)]
    topic: Annotated[str, Field(min_length=1, max_length=249)]
    sasl_username: Annotated[str | None, Field(default=None, max_length=256)]
    sasl_password: Annotated[str | None, Field(default=None, max_length=512)]
    tls: bool = False


class S3EndpointCreate(Request):
    kind: Literal["s3"]
    url: Url  # S3 endpoint URL (e.g. https://s3.example.com), checked with SsrfGuard
    description: Description = None
    filters: Filters
    max_in_flight: MaxInFlight = 10
    rate_limit: RateLimit = None
    headers: Headers = None
    ordered: bool = False
    transform: dict[str, Any] | None = None
    s3: S3DestinationIn

    _filters = field_validator("filters")(_unique)


class KafkaEndpointCreate(Request):
    kind: Literal["kafka"]
    url: Url | None = None
    description: Description = None
    filters: Filters
    max_in_flight: MaxInFlight = 10
    rate_limit: RateLimit = None
    headers: Headers = None
    ordered: bool = False
    transform: dict[str, Any] | None = None
    kafka: KafkaDestinationIn

    _filters = field_validator("filters")(_unique)


def _kind(value: Any) -> str:
    kind = value.get("kind", "http") if isinstance(value, dict) else getattr(value, "kind", "http")
    return f"kind:{kind}"  # errors.field_name drops "kind:" parts, so fields stay "filters[1]"


EndpointCreate = Annotated[
    Annotated[HttpEndpointCreate, Tag("kind:http")]
    | Annotated[S3EndpointCreate, Tag("kind:s3")]
    | Annotated[KafkaEndpointCreate, Tag("kind:kafka")],
    Discriminator(_kind),
]


class EndpointPatch(Request):
    """Fields left out keep their value; `filters` replaces the list; a new URL is re-checked."""

    url: Url | None = None
    description: Description = None
    filters: Filters | None = None
    max_in_flight: MaxInFlight | None = None
    rate_limit: RateLimit = None  # null removes the limit
    headers: Headers = None  # replaces every custom header
    ordered: bool | None = None
    transform: dict[str, Any] | None = None  # null removes transformation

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
    max_in_flight: int
    rate_limit: int | None
    headers: dict[str, str]  # custom header names, each value shown as ******** (FR-END-08)
    ordered: bool = False
    transform: dict[str, Any] | None = None
    kind: str = "http"


class EndpointPage(BaseModel):
    data: list[EndpointOut]
    next_cursor: str | None


class SecretOut(BaseModel):
    version: int
    scheme: str
    secret: str | None  # v1: whsec_ + standard Base64 of the 32 bytes; v2a/mldsa65: null
    public_key: str | None = None  # v2a/mldsa65: whpk_ + Base64; private key never leaves
    valid_until: Timestamp | None


class SecretRotate(Request):
    scheme: Literal["v1", "v2a", "mldsa65"] | None = None  # None keeps current (FR-SEC-08)


class SecretReveal(BaseModel):
    data: list[SecretOut]
