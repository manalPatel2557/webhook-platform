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
from typing import Any

MAX_BYTES = 4096  # DR-05
MASK = "[REDACTED]"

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


def redact(raw: bytes) -> str:
    """The stored excerpt: redacted text of at most MAX_BYTES UTF-8 bytes."""
    text = raw[:MAX_BYTES].decode("utf-8", "replace")
    with contextlib.suppress(ValueError):  # not JSON, or cut off at 4 KB: patterns still apply
        text = json.dumps(_mask(json.loads(text)), ensure_ascii=False)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    # masks can lengthen the text; cut on a character boundary to stay within the column CHECK
    return text.encode()[:MAX_BYTES].decode("utf-8", "ignore")
