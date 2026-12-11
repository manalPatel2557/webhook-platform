"""FR-ING-06 and DB-07: the envelope bytes."""

import json
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from webhooks.domain.payload_envelope import build_envelope

_AT = datetime(2026, 12, 10, 13, 5, 9, 123456, tzinfo=UTC)


def test_shape_and_timestamp() -> None:
    body = build_envelope("invoice.paid", _AT, {"invoice_id": "in_42", "amount": 12999})
    assert body == (
        b'{"type":"invoice.paid","timestamp":"2026-12-10T13:05:09.123Z",'
        b'"data":{"invoice_id":"in_42","amount":12999}}'
    )


def test_timestamp_converted_to_utc() -> None:
    ist = _AT.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert b'"2026-12-10T13:05:09.123Z"' in build_envelope("a", ist, {})


def test_sender_digits_survive() -> None:
    text = '{"big": 12345678901234567891, "price": 1.10, "tiny": 1e-7, "list": [true, null]}'
    data = json.loads(text, parse_float=Decimal)
    body = build_envelope("a", _AT, data)
    assert b'"big":12345678901234567891' in body
    assert b'"price":1.10' in body
    assert json.loads(body, parse_float=Decimal)["data"] == data  # still valid JSON


def test_unicode_and_escapes() -> None:
    body = build_envelope("a", _AT, {"name": 'Zoë "Z"\n'})
    assert '"name":"Zoë \\"Z\\"\\n"'.encode() in body


@pytest.mark.parametrize("bad", [Decimal("NaN"), Decimal("Infinity"), float("nan")])
def test_non_finite_numbers_rejected(bad: object) -> None:
    with pytest.raises(ValueError, match="JSON"):
        build_envelope("a", _AT, {"x": bad})
