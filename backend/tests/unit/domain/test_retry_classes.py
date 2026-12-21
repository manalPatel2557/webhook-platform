"""FR-DEL-13: every failure gets one retry class, read from the configuration table."""

from pathlib import Path

import pytest

from webhooks.domain.retry_classes import (
    ErrorClass,
    RetryClass,
    RetryClassConfigError,
    RetryClassTable,
    parse_retry_class_table,
)

CONFIG = Path(__file__).parents[3] / "config" / "retry_classes.toml"


@pytest.fixture(scope="module")
def table() -> RetryClassTable:
    return parse_retry_class_table(CONFIG.read_text())


@pytest.mark.parametrize(
    ("error", "status", "expected"),
    [
        (ErrorClass.HTTP, 408, RetryClass.LONG),  # FR-DEL-13 acceptance criterion
        (ErrorClass.HTTP, 401, RetryClass.SHORT),
        (ErrorClass.HTTP, 410, RetryClass.DISABLE),
        (ErrorClass.SSRF_BLOCKED, None, RetryClass.NO_RETRY),
        (ErrorClass.HTTP, 429, RetryClass.LONG),
        (ErrorClass.HTTP, 404, RetryClass.SHORT),
        (ErrorClass.HTTP, 500, RetryClass.LONG),
        (ErrorClass.HTTP, 503, RetryClass.LONG),
        (ErrorClass.REDIRECT, None, RetryClass.SHORT),
        (ErrorClass.DNS, None, RetryClass.LONG),
        (ErrorClass.CONNECT, None, RetryClass.LONG),
        (ErrorClass.TLS, None, RetryClass.LONG),
        (ErrorClass.TIMEOUT, None, RetryClass.LONG),
        (ErrorClass.KEY_UNAVAILABLE, None, RetryClass.LONG),
        (ErrorClass.UNSEALABLE, None, RetryClass.NO_RETRY),  # P1-02
    ],
)
def test_shipped_table(
    table: RetryClassTable, error: ErrorClass, status: int | None, expected: RetryClass
) -> None:
    assert table.classify(error, status) is expected


def test_http_failure_needs_a_status(table: RetryClassTable) -> None:
    with pytest.raises(ValueError, match="status code"):
        table.classify(ErrorClass.HTTP)


def test_status_outside_every_range(table: RetryClassTable) -> None:
    with pytest.raises(ValueError, match="no retry class"):
        table.classify(ErrorClass.HTTP, 302)  # 3xx is classified as ErrorClass.REDIRECT


_VALID = CONFIG.read_text()


@pytest.mark.parametrize(
    "broken",
    [
        "not = [toml",
        _VALID.replace('dns = "long"', 'dns = "forever"'),  # unknown class
        _VALID.replace('dns = "long"\n', ""),  # an error kind left out
        _VALID.replace('"400-499" = "short"', '"400-450" = "short"'),  # 451..499 uncovered
        _VALID.replace("[status_ranges]", "[ranges]"),  # missing section
    ],
)
def test_broken_tables_are_rejected(broken: str) -> None:
    with pytest.raises(RetryClassConfigError):
        parse_retry_class_table(broken)
