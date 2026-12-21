"""Which retry class a failed attempt belongs to (FR-DEL-13, decision D2).

The mapping lives in one configuration table, `backend/config/retry_classes.toml`, not in
code. This module parses that table and answers one question: given how an attempt
failed, is the failure long, short, disable or no-retry?
"""

import tomllib
from dataclasses import dataclass
from enum import StrEnum

from webhooks.core.errors import WebhookError


class RetryClass(StrEnum):
    LONG = "long"  # network, DNS, TLS, timeout, 408, 429, 5xx: about 3 days of retries
    SHORT = "short"  # other 4xx and 3xx: 3 attempts over about an hour
    DISABLE = "disable"  # 410 Gone: disable the endpoint (FR-DEL-11)
    NO_RETRY = "no_retry"  # blocked by SSRF rules: dead at once


class ErrorClass(StrEnum):
    """How an attempt failed, as stored in delivery_attempts.error_class (FR-LOG-02)."""

    DNS = "dns"
    CONNECT = "connect"
    TLS = "tls"
    TIMEOUT = "timeout"
    REDIRECT = "redirect"  # any 3xx; redirects are never followed (FR-DEL-09)
    HTTP = "http"  # a non-2xx, non-3xx status code
    SSRF_BLOCKED = "ssrf_blocked"
    KEY_UNAVAILABLE = "key_unavailable"  # wrapping master key is not loaded
    UNSEALABLE = "unsealable"  # a stored sealed value is damaged or undecodable (P1-02)


class RetryClassConfigError(WebhookError):
    code = "invalid_retry_class_config"


@dataclass(frozen=True)
class RetryClassTable:
    by_error: dict[ErrorClass, RetryClass]
    by_status: dict[int, RetryClass]  # exact codes; checked before the ranges
    by_range: tuple[tuple[int, int, RetryClass], ...]  # inclusive (low, high, class)

    def classify(self, error: ErrorClass, status_code: int | None = None) -> RetryClass:
        if error is not ErrorClass.HTTP:
            return self.by_error[error]
        if status_code is None:
            raise ValueError("an HTTP failure needs its status code")
        if status_code in self.by_status:
            return self.by_status[status_code]
        for low, high, retry_class in self.by_range:
            if low <= status_code <= high:
                return retry_class
        raise ValueError(f"no retry class for status {status_code}")


def parse_retry_class_table(text: str) -> RetryClassTable:
    """Build the table from TOML text and check that it covers every failure kind."""
    try:
        data = tomllib.loads(text)
        by_error = {ErrorClass(k): RetryClass(v) for k, v in data["errors"].items()}
        by_status = {int(k): RetryClass(v) for k, v in data["status"].items()}
        by_range = tuple(
            (int(low), int(high), RetryClass(v))
            for low, high, v in (
                (*key.split("-"), value) for key, value in data["status_ranges"].items()
            )
        )
    except (tomllib.TOMLDecodeError, KeyError, ValueError, TypeError) as exc:
        raise RetryClassConfigError(f"invalid retry class table: {exc}") from exc

    missing = set(ErrorClass) - {ErrorClass.HTTP} - set(by_error)
    if missing:
        raise RetryClassConfigError(f"no retry class for errors: {sorted(missing)}")
    covered = {code for low, high, _ in by_range for code in range(low, high + 1)}
    if not set(range(400, 600)) <= covered | set(by_status):
        raise RetryClassConfigError("status ranges must cover every code from 400 to 599")
    return RetryClassTable(by_error, by_status, by_range)
