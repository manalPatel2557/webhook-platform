"""JSON logs with request, tenant and message IDs, and redaction (NFR-OBS-02, FR-OPS-07).

Every line is one JSON object: time, level, logger, message, the IDs bound for the current
request or delivery, any `extra` fields, and the traceback if there is one. Before a line is
written, URLs lose their userinfo and query string and credential-shaped values are masked,
so a secret that reaches a log message by mistake still never reaches the log.

`bind()` sets an ID for the current asyncio task and the tasks it starts; the handler's filter
copies the bound IDs onto each record when it is logged, so the formatter can run later.
"""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import IO

IDS = ("request_id", "tenant_id", "message_id")
_bound: dict[str, ContextVar[str | None]] = {name: ContextVar(name, default=None) for name in IDS}

MASK = "[REDACTED]"
_URL = re.compile(  # scheme, then userinfo (dropped), host, path, then query or fragment (dropped)
    r"\b([a-z][a-z0-9+.-]*://)(?:[^/\s@?#]*@)?([^/\s?#]*)([^\s?#]*)(?:[?#][^\s\"']*)?"
)
_SECRETS = [
    (re.compile(r"\b(bearer|basic)\s+[^\s\",;]+", re.I), rf"\1 {MASK}"),
    (re.compile(r"\b(?:whsec|whsk|whk|sk|rk|pk)_[A-Za-z0-9_+/=-]{8,}"), MASK),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*"), MASK),  # JWT
]
# attributes every LogRecord has; anything else on a record came from `extra`
_STANDARD = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "color_message",  # uvicorn's copy of the message with terminal colours
}


def bind(**ids: str | None) -> None:
    """Attach IDs (`request_id`, `tenant_id`, `message_id`) to the lines logged from here."""
    for name, value in ids.items():
        _bound[name].set(value)


def redact(text: str) -> str:
    text = _URL.sub(r"\1\2\3", text)  # keep scheme, host and path only
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


class _Stamp(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        for name in IDS:
            if getattr(record, name, None) is None:
                setattr(record, name, _bound[name].get())
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC)  # UTC (DR-03)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD:
                line[key] = redact(value) if isinstance(value, str) else value
        for name in IDS:
            line.setdefault(name, None)
        if record.exc_info:
            line["error"] = redact(self.formatException(record.exc_info))
        return json.dumps(line, default=lambda value: redact(str(value)))


def handler(stream: IO[str] | None = None) -> logging.Handler:
    """A handler that writes redacted JSON lines; `logging.json` uses it for uvicorn too."""
    out = logging.StreamHandler(stream or sys.stdout)
    out.setFormatter(JsonFormatter())
    out.addFilter(_Stamp())
    return out


def configure(level: int = logging.INFO, stream: IO[str] | None = None) -> None:
    """Send every log line through one JSON handler (the worker; the API uses `logging.json`)."""
    root = logging.getLogger()
    root.handlers = [handler(stream)]
    root.setLevel(level)
