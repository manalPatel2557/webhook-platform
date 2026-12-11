"""The delivered body: `{type, timestamp, data}` as exact bytes (FR-ING-06, DB-07).

Ingestion builds these bytes once and stores them; every attempt, retry and replay sends the
stored bytes unchanged, because the signature covers them. The API parses `data` with
`parse_float=Decimal`, so decimals keep the digits the sender wrote (`1.10` stays `1.10`) and
Python ints keep any size, which a float would round.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal


def build_envelope(event_type: str, timestamp: datetime, data: dict[str, object]) -> bytes:
    stamp = timestamp.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    text = f'{{"type":{_json(event_type)},"timestamp":"{stamp}","data":{_json(data)}}}'
    return text.encode()


def _json(value: object) -> str:
    if isinstance(value, dict):
        return "{" + ",".join(f"{_json(k)}:{_json(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_json(v) for v in value) + "]"
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("NaN and Infinity are not JSON")
        return str(value)  # keeps the sender's digits; exponents print as 1E+5, still valid JSON
    return json.dumps(value, ensure_ascii=False, allow_nan=False)  # str, int, bool, None
