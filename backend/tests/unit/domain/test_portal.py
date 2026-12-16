"""FR-POR-02: a portal session gets only the end customer's scopes, all of them real scope names."""

from webhooks.domain import api_keys, portal


def test_portal_scopes_are_known_scopes() -> None:
    assert portal.SCOPES <= api_keys.SCOPES  # a typo would silently deny the customer


def test_the_customer_never_sends_or_manages_the_tenant() -> None:
    forbidden = {"messages:write", "portal:write", "applications:write", "event_types:write"}
    assert not portal.SCOPES & forbidden
