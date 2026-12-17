"""Idempotency fingerprint: SHA-256 over RFC 8785 canonical JSON (DR-06).

Two requests with the same idempotency key are "the same" when application, event type and
payload match, ignoring whitespace and key order. RFC 8785 (JCS) fixes one byte form for any
JSON value: keys sorted by UTF-16 code units, no whitespace, numbers printed as JavaScript
prints a double. Integers above 2^53 therefore round in the fingerprint (not in the body).
"""

import hashlib
import json
from decimal import Decimal


def fingerprint(
    application_id: str,
    event_type: str,
    data: dict[str, object],
    ordering_key: str | None = None,
) -> str:
    payload: list[object] = [application_id, event_type, data]
    if ordering_key is not None:
        payload.append(ordering_key)
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def canonical_json(value: object) -> bytes:
    return _jcs(value).encode()  # lone surrogates raise UnicodeEncodeError, as RFC 8785 requires


def _jcs(value: object) -> str:
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))  # UTF-16 code-unit order
        return "{" + ",".join(f"{_jcs(k)}:{_jcs(value[k])}" for k in keys) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_jcs(v) for v in value) + "]"
    if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
        return _es6_number(float(value))
    return json.dumps(value, ensure_ascii=False)  # str, bool, None: same escapes as JCS


def _es6_number(x: float) -> str:
    """ECMAScript Number.prototype.toString, which RFC 8785 section 3.2.2.3 requires."""
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError("NaN and Infinity are not JSON")
    if x == 0:
        return "0"  # also -0
    sign = "-" if x < 0 else ""
    # repr gives the shortest digits that round-trip, as ECMAScript does
    _, digit_tuple, exp = Decimal(repr(abs(x))).normalize().as_tuple()
    digits = "".join(map(str, digit_tuple))
    k, n = len(digits), len(digits) + int(exp)  # value = 0.digits * 10^n
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * -n + digits
    mantissa = digits if k == 1 else digits[0] + "." + digits[1:]
    return f"{sign}{mantissa}e{n - 1:+d}"
