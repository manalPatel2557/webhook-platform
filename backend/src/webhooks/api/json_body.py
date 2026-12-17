"""Strict JSON body parser shared by message ingestion and inbound webhooks (C.8.1, DB-07, T20)."""

import json
from decimal import Decimal
from typing import NoReturn

from webhooks.core.errors import BadRequestError, PayloadTooLargeError

MAX_DEPTH = 64


def _no_constants(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("duplicate key")
    return found


def _too_deep(value: object, depth: int = 1) -> bool:
    if depth > MAX_DEPTH:
        return True
    children = (
        value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    )
    return any(_too_deep(child, depth + 1) for child in children)


def parse_json_body(raw: bytes, max_bytes: int) -> object:
    """Parse JSON keeping Decimal digits, rejecting NaN/Infinity, duplicate keys and depth > 64."""
    if len(raw) > max_bytes:
        raise PayloadTooLargeError(f"The request is above {max_bytes} bytes.")
    try:
        parsed: object = json.loads(
            raw,
            parse_float=Decimal,
            parse_constant=_no_constants,
            object_pairs_hook=_no_duplicates,
        )
    except (ValueError, RecursionError):
        raise BadRequestError("Request body is not valid JSON.") from None
    if _too_deep(parsed):
        raise BadRequestError(f"Request body is nested deeper than {MAX_DEPTH} levels.")
    return parsed
