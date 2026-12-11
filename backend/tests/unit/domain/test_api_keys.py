"""Key format and scope rules (FR-KEY-01, C.8.2)."""

import pytest

from webhooks.domain.api_keys import allows, format_key, parse_key

_ID = "key_01JF3Q8V0Z6G2N8M4B7K5C1D9E"
_SECRET = "a_b-" + "c" * 39  # base64url secrets may contain _ and -


def test_a_formatted_key_parses_back() -> None:
    assert parse_key(format_key(_ID, _SECRET)) == (_ID, _SECRET)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "whk_",
        f"whs_{_ID}_{_SECRET}",
        f"whk_{_ID}{_SECRET}",
        f"whk_{_ID}_{_SECRET}x",
        f"whk_{_ID}_{_SECRET[:-1]}",
        f"whk_key_01JF3Q8V0Z6G2N8M4B7K5C1D9I_{_SECRET}",  # I is not Crockford base32
        f"whk_{_ID}_{_SECRET[:-1]}=",
    ],
)
def test_malformed_keys_do_not_parse(token: str) -> None:
    assert parse_key(token) is None


@pytest.mark.parametrize(
    ("held", "needed", "ok"),
    [
        ({"applications:write"}, "applications:write", True),
        ({"applications:write"}, "applications:read", True),  # write includes read
        ({"applications:read"}, "applications:write", False),
        ({"messages:write"}, "applications:read", False),
        ({"secrets:reveal"}, "secrets:reveal", True),
    ],
)
def test_scopes(held: set[str], needed: str, ok: bool) -> None:
    assert allows(frozenset(held), needed) is ok
