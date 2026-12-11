"""DR-06: RFC 8785 canonical JSON and the idempotency fingerprint."""

import json
from decimal import Decimal

import pytest

from webhooks.domain.fingerprint import canonical_json, fingerprint


def test_rfc8785_section_3_2_2_example() -> None:
    text = (
        '{"numbers": [333333333.33333329, 1E30, 4.50, 2e-3, 0.000000000000000000000000001],'
        ' "string": "\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/",'
        ' "literals": [null, true, false]}'
    )
    expected = (
        '{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],'
        '"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}'
    )
    assert canonical_json(json.loads(text, parse_float=Decimal)) == expected.encode()


def test_rfc8785_key_order_is_utf16() -> None:
    keys = ["€", "\r", "דּ", "1", "\U0001f600", "\u0080", "ö"]
    out = canonical_json(dict.fromkeys(keys, 0)).decode()
    # U+1F600 is the surrogate pair D83D DE00, so it sorts before U+FB33 in UTF-16
    order = ["\r", "1", "\u0080", "ö", "€", "\U0001f600", "דּ"]
    assert out == "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:0" for k in order) + "}"


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (0, "0"),
        (-0.0, "0"),
        (1e21, "1e+21"),
        (1e20, "100000000000000000000"),
        (0.000001, "0.000001"),
        (1e-7, "1e-7"),
        (-1.5, "-1.5"),
        (123.456, "123.456"),
        (2**53 + 1, "9007199254740992"),  # rounds as a double, which is why DR-06 says so
        (5e-324, "5e-324"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
    ],
)
def test_es6_numbers(number: float, text: str) -> None:
    assert canonical_json(number) == text.encode()


def test_non_finite_rejected() -> None:
    with pytest.raises(ValueError, match="JSON"):
        canonical_json(Decimal("1e400"))  # overflows to infinity as a double


def test_whitespace_and_key_order_do_not_change_fingerprint() -> None:
    a = json.loads('{"a": 1, "b": {"y": [1, 2], "x": 1.0}}', parse_float=Decimal)
    b = json.loads('{"b":{"x":1,"y":[1,2]},"a":1}', parse_float=Decimal)
    assert fingerprint("app_1", "invoice.paid", a) == fingerprint("app_1", "invoice.paid", b)


def test_application_event_type_and_payload_all_count() -> None:
    base = fingerprint("app_1", "invoice.paid", {"a": 1})
    assert fingerprint("app_2", "invoice.paid", {"a": 1}) != base
    assert fingerprint("app_1", "invoice.sent", {"a": 1}) != base
    assert fingerprint("app_1", "invoice.paid", {"a": 2}) != base
    assert len(base) == 64
