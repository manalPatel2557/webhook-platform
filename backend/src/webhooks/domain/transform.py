"""Declarative payload transformation templates (FR-TRN-01, FR-TRN-02, D6).

Pure Python / standard library only. A template is a JSON object mirroring the desired output
`data` object:
- `{"$path": "a.b"}` selects `data["a"]["b"]` (supports dot-separated dict keys or integer list
  indices).
- Other strings, numbers, booleans, null, arrays, and nested objects are emitted as constants
  with any nested `{"$path": ...}` leaves resolved.
- No user code, functions, network, or file access; template size <= 16 KiB; depth <= 32;
  at most 64 `$path` selectors.
"""

import json
import re
from datetime import datetime
from typing import Any

from webhooks.domain.messages import MAX_BODY_BYTES
from webhooks.domain.payload_envelope import build_envelope

MAX_TEMPLATE_BYTES = 16_384
MAX_TEMPLATE_DEPTH = 32
MAX_TEMPLATE_PATHS = 64  # each $path may copy the whole payload; bounds output memory
_PATH_PART = re.compile(r"^[A-Za-z0-9_-]+$")


class TransformError(Exception):
    """Raised when a template cannot evaluate against a message's data or exceeds 256 KiB."""


def validate_template(template: object) -> str | None:
    """Return an error message if `template` is invalid or over 16 KiB, else None."""
    if not isinstance(template, dict):
        return "Transform template must be a JSON object."
    encoded = json.dumps(template, separators=(",", ":"), ensure_ascii=False).encode()
    if len(encoded) > MAX_TEMPLATE_BYTES:
        return f"Transform template exceeds {MAX_TEMPLATE_BYTES} bytes."
    if encoded.count(b'"$path"') > MAX_TEMPLATE_PATHS:
        return f"Transform template has more than {MAX_TEMPLATE_PATHS} `$path` selectors."
    return _validate_node(template, depth=1)


def _validate_node(node: object, depth: int) -> str | None:
    if depth > MAX_TEMPLATE_DEPTH:
        return f"Transform template is nested deeper than {MAX_TEMPLATE_DEPTH} levels."
    if isinstance(node, dict):
        if "$path" in node:
            path = node["$path"]
            if len(node) != 1 or not isinstance(path, str) or not _valid_path(path):
                return "`$path` must be the sole key and name a dot-separated field path."
            return None
        for k, v in node.items():
            if not isinstance(k, str) or k.startswith("$"):
                return f"Unsupported template operator or key: {k!r}."
            if err := _validate_node(v, depth + 1):
                return err
        return None
    if isinstance(node, list):
        for item in node:
            if err := _validate_node(item, depth + 1):
                return err
        return None
    if node is None or isinstance(node, str | int | float | bool):
        return None
    return "Unsupported value type in transform template."


def _valid_path(path: str) -> bool:
    parts = path.split(".")
    return bool(parts) and all(bool(_PATH_PART.fullmatch(part)) for part in parts)


def _resolve_path(data: dict[str, object], path: str) -> object:
    cur: object = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and 0 <= int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise TransformError(f"Path not found in payload data: {path}")
    return cur


def _eval_node(node: object, data: dict[str, object]) -> object:
    if isinstance(node, dict):
        if "$path" in node:
            return _resolve_path(data, str(node["$path"]))
        return {k: _eval_node(v, data) for k, v in node.items()}
    if isinstance(node, list):
        return [_eval_node(item, data) for item in node]
    return node


def apply_template(template: dict[str, Any], data: dict[str, object]) -> dict[str, object]:
    result = _eval_node(template, data)
    if not isinstance(result, dict):
        raise TransformError("Transform output must be a JSON object.")
    return result


def build_transformed_envelope(
    event_type: str, created_at: datetime, template: dict[str, Any], data: dict[str, object]
) -> bytes:
    transformed = apply_template(template, data)
    try:
        body = build_envelope(event_type, created_at, transformed)
    except UnicodeEncodeError as exc:
        raise TransformError("Transformed envelope is not valid Unicode.") from exc
    if len(body) > MAX_BODY_BYTES:
        raise TransformError(f"Transformed envelope exceeds {MAX_BODY_BYTES} bytes.")
    return body
