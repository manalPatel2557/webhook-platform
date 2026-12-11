"""Event-type names and subscription filters (FR-APP-02, FR-END-03, DB-11).

An endpoint subscribes with a list of filters:
  - an exact event type:  `invoice.paid`
  - a prefix ending `.*`: `invoice.*` matches every type below `invoice` (not `invoice` itself)
  - `*`:                  every event type
Matching runs in Python, not SQL, because SQL LIKE treats `_` in event types as a wildcard.
"""

import re
from collections.abc import Iterable

_SEGMENTS = r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)*"
_EVENT_TYPE = re.compile(_SEGMENTS)
_PATTERN = re.compile(rf"\*|{_SEGMENTS}(?:\.\*)?")


def is_valid_event_type(name: str) -> bool:
    return _EVENT_TYPE.fullmatch(name) is not None


def is_valid_pattern(pattern: str) -> bool:
    return _PATTERN.fullmatch(pattern) is not None


def matches(pattern: str, event_type: str) -> bool:
    if pattern == "*":
        return True
    if pattern.endswith(".*"):
        return event_type.startswith(pattern[:-1])  # keeps the dot: "invoice." prefix
    return pattern == event_type


def matches_any(patterns: Iterable[str], event_type: str) -> bool:
    return any(matches(p, event_type) for p in patterns)
