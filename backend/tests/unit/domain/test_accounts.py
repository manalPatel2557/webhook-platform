"""FR-AUTH-01 and DB-14: email normalisation and session validity."""

from datetime import UTC, datetime, timedelta

import pytest

from webhooks.domain.accounts import StoredSession, normalise_email

_NOW = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Ann@Example.COM", "ann@example.com"), ("  bob@x.io \n", "bob@x.io")],
)
def test_emails_are_normalised(raw: str, expected: str) -> None:
    assert normalise_email(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "ann", "ann@", "@x.io", "ann@x", "a b@x.io", "a@" + "x" * 250 + ".io"]
)
def test_invalid_emails_are_rejected(raw: str) -> None:
    with pytest.raises(ValueError, match="email"):
        normalise_email(raw)


@pytest.mark.parametrize(
    ("expires_in", "revoked", "valid"),
    [
        (timedelta(minutes=1), False, True),
        (timedelta(0), False, False),
        (timedelta(minutes=1), True, False),
    ],
)
def test_session_validity(expires_in: timedelta, revoked: bool, valid: bool) -> None:
    session = StoredSession("usr_1", _NOW + expires_in, _NOW if revoked else None)
    assert session.is_valid(_NOW) is valid
