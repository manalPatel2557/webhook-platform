"""Redaction of captured response bodies (FR-LOG-02, DR-05, threat T15).

A receiver's answer may echo credentials or personal data back, so when a tenant turns
capture on, what is stored is at most 4 KB of text with:
  - in a JSON body, the value of every key named like password, secret, token, key,
    authorization or cookie replaced;
  - then, in any body (also truncated JSON or form data), `Bearer x` and `Basic x` values,
    `name=value` and `"name": "value"` pairs with such names, and well-known token shapes
    (`whsec_...`, `sk_...`, JWTs) replaced.
Redacting too much is safe; too little is not, so the patterns are broad.
"""

import contextlib
import json
import re
from collections.abc import Iterable
from typing import Any

MAX_BYTES = 4096  # DR-05
MASK = "[REDACTED]"
SAFE_RESPONSE_HEADERS = frozenset(
    {"content-type", "content-length", "retry-after", "x-request-id"}
)  # FR-LOG-07

_SENSITIVE = re.compile(r"password|passwd|secret|token|key|authori[sz]ation|cookie", re.I)
_PATTERNS = [
    (re.compile(r"\b(bearer|basic)\s+[^\s\",;]+", re.I), rf"\1 {MASK}"),
    (
        re.compile(
            r"((?:password|passwd|secret|token|api[_-]?key|access[_-]?key|authori[sz]ation|cookie)"
            r"\w*\"?\s*[:=]\s*\"?(?:(?:bearer|basic)\s+)?)[^\"\s,&;}]+",
            re.I,
        ),
        rf"\1{MASK}",
    ),
    (re.compile(r"\b(?:whsec|whsk|whk|sk|rk|pk)_[A-Za-z0-9_+/=-]{8,}"), MASK),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*"), MASK),  # JWT
]


def _mask(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: MASK if _SENSITIVE.search(k) else _mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask(v) for v in value]
    return value


def _redact_text(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _fit_utf8(text: str, limit: int) -> str:
    return text.encode()[:limit].decode("utf-8", "ignore")


def redact(raw: bytes) -> str:
    """The stored excerpt: redacted text of at most MAX_BYTES UTF-8 bytes."""
    text = raw[:MAX_BYTES].decode("utf-8", "replace")
    with contextlib.suppress(ValueError):  # not JSON, or cut off at 4 KB: patterns still apply
        text = json.dumps(_mask(json.loads(text)), ensure_ascii=False)
    # masks can lengthen the text; cut on a character boundary to stay within the column CHECK
    return _fit_utf8(_redact_text(text), MAX_BYTES)


def redact_headers(headers: Iterable[tuple[str, str]]) -> str | None:
    """Allowlisted response headers as compact JSON, redacted and capped (FR-LOG-07)."""
    collected: dict[str, str] = {}
    for raw_name, raw_value in headers:
        name = raw_name.lower()
        if name not in SAFE_RESPONSE_HEADERS:
            continue
        value = _redact_text(raw_value)
        collected[name] = f"{collected[name]}, {value}" if name in collected else value
    if not collected:
        return None
    while True:
        encoded = json.dumps(collected, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        excess = len(encoded.encode()) - MAX_BYTES
        if excess <= 0:
            return encoded
        key = max(collected, key=lambda k: len(collected[k].encode()))
        current = collected[key].encode()
        if not current:
            return None
        collected[key] = _fit_utf8(collected[key], max(0, len(current) - excess))
