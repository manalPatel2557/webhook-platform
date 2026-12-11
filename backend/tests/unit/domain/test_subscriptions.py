"""FR-APP-02 and FR-END-03: event-type names and subscription filters."""

import pytest

from webhooks.domain.subscriptions import (
    is_valid_event_type,
    is_valid_pattern,
    matches,
    matches_any,
)


@pytest.mark.parametrize(
    ("name", "valid"),
    [
        ("invoice.paid", True),
        ("invoice", True),
        ("user_profile.updated_v2", True),
        ("invoice paid!", False),  # FR-APP-02 acceptance criterion
        ("invoice..paid", False),
        (".invoice", False),
        ("invoice.", False),
        ("invoice.*", False),
        ("", False),
        ("invoice.paid\n", False),  # fullmatch: no trailing newline sneaks through
        ("invöice", False),  # ASCII only
    ],
)
def test_event_type_names(name: str, valid: bool) -> None:
    assert is_valid_event_type(name) is valid


@pytest.mark.parametrize(
    ("pattern", "valid"),
    [
        ("*", True),
        ("invoice.*", True),
        ("invoice.line.*", True),
        ("invoice.paid", True),
        ("invoice*", False),
        ("*.paid", False),
        ("invoice.*.paid", False),
        ("**", False),
    ],
)
def test_patterns(pattern: str, valid: bool) -> None:
    assert is_valid_pattern(pattern) is valid


@pytest.mark.parametrize(
    ("event_type", "expected"),
    [
        ("invoice.paid", True),
        ("invoice.line.added", True),
        ("invoice", False),  # the prefix itself is not "below" it
        ("invoices.paid", False),  # prefix match stops at the dot
        ("user.created", False),
    ],
)
def test_prefix_filter(event_type: str, expected: bool) -> None:
    """FR-END-03 acceptance criterion: `invoice.*` matches the first two only."""
    assert matches("invoice.*", event_type) is expected


def test_exact_and_star() -> None:
    assert matches("invoice.paid", "invoice.paid")
    assert not matches("invoice.paid", "invoice.paid.late")
    assert matches("*", "anything.at.all")


def test_underscore_is_not_a_wildcard() -> None:
    """Why matching is not done with SQL LIKE (DB-11)."""
    assert not matches("user_created", "userXcreated")


def test_matches_any() -> None:
    assert matches_any(["user.*", "invoice.paid"], "invoice.paid")
    assert not matches_any([], "invoice.paid")
