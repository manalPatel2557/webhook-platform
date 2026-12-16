"""JSON Schema checks for event types (FR-APP-03), Draft 2020-12.

Only local references (`#...`) are allowed: a schema never makes the platform fetch a URL.
"""

import json
from collections.abc import Iterable

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from webhooks.domain.event_types import MAX_SCHEMA_BYTES

MAX_REPORTED = 10  # errors listed in one 422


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
    return None


def _field(path: Iterable[object]) -> str:
    """["items", 0, "id"] -> "data.items[0].id", the field style of C.8.3."""
    name = "data"
    for part in path:
        name += f"[{part}]" if isinstance(part, int) else f".{part}"
    return name


def schema_errors(schema: dict[str, object], data: object) -> list[dict[str, str]]:
    """The C.8.3 details for each way `data` breaks `schema`; empty if it matches."""
    errors = sorted(
        Draft202012Validator(schema).iter_errors(data), key=lambda e: _field(e.absolute_path)
    )
    return [
        {"field": _field(e.absolute_path), "code": "schema_mismatch", "message": e.message}
        for e in errors[:MAX_REPORTED]
    ]
