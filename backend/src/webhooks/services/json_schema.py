"""JSON Schema checks for event types (FR-APP-03), Draft 2020-12.

Only local references (`#...`) are allowed: a schema never makes the platform fetch a URL.

Messages are validated with jsonschema-rs and its linear-time regex engine (P1-03): a tenant's
`pattern` cannot backtrack catastrophically, so one message cannot pin the API's event loop.
That engine has no lookaround or backreferences; schemas using them are refused on save.
"""

import json
from collections.abc import Iterable
from functools import lru_cache

import jsonschema_rs
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from webhooks.domain.event_types import MAX_SCHEMA_BYTES

MAX_REPORTED = 10  # errors listed in one 422
UNSUPPORTED = "The event type schema cannot be used by this platform any more; update it."


def _remote_refs(node: object) -> bool:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("$ref", "$dynamicRef") and not str(value).startswith("#"):
                return True
            if _remote_refs(value):
                return True
    elif isinstance(node, list):
        return any(_remote_refs(item) for item in node)
    return False


# Each regex compiles within these limits (bytes) or the schema is refused on save.
REGEX_OPTIONS = jsonschema_rs.RegexOptions(size_limit=256 * 1024, dfa_size_limit=1024 * 1024)
BUILD_ERRORS = (ValueError, jsonschema_rs.ReferencingError)  # what the engine raises on a refusal


@lru_cache(maxsize=64)
def _compiled(text: str) -> jsonschema_rs.Validator:
    return jsonschema_rs.Draft202012Validator(  # draft pinned, like check_schema
        json.loads(text), validate_formats=False, pattern_options=REGEX_OPTIONS, offline=True
    )


def _validator(schema: dict[str, object]) -> jsonschema_rs.Validator:
    """Linear-time regex, no network, built once per schema text; BUILD_ERRORS if refused."""
    return _compiled(json.dumps(schema, sort_keys=True))


def schema_problem(schema: dict[str, object]) -> str | None:
    """Why `schema` cannot be registered, or None if it can."""
    if len(json.dumps(schema)) > MAX_SCHEMA_BYTES:
        return f"The schema is above {MAX_SCHEMA_BYTES} bytes."
    if _remote_refs(schema):
        return "Only local references ($ref starting with #) are allowed."
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as error:
        return f"Not a valid JSON Schema: {error.message}"
    try:
        _validator(schema)
    except BUILD_ERRORS:
        return "The schema cannot be compiled (patterns may not use lookaround or backreferences)."
    return None


def _field(path: Iterable[object]) -> str:
    """["items", 0, "id"] -> "data.items[0].id", the field style of C.8.3."""
    name = "data"
    for part in path:
        name += f"[{part}]" if isinstance(part, int) else f".{part}"
    return name


def schema_errors(schema: dict[str, object], data: object) -> list[dict[str, str]]:
    """The C.8.3 details for each way `data` breaks `schema`; empty if it matches."""
    try:
        validator = _validator(schema)
    except BUILD_ERRORS:  # saved before P1-03, refused by the engine
        return [{"field": "data", "code": "schema_mismatch", "message": UNSUPPORTED}]
    errors = sorted(validator.iter_errors(data), key=lambda e: _field(e.instance_path))
    return [
        {"field": _field(e.instance_path), "code": "schema_mismatch", "message": e.message}
        for e in errors[:MAX_REPORTED]
    ]
