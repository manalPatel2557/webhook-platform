"""FR-DEL-01 and FR-SEC-04: Standard Webhooks v1 signing."""

import base64

import pytest

from webhooks.security.signing import signature_header

# Test vector from the Standard Webhooks reference libraries
_KEY = base64.b64decode("MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw")
_MSG_ID = "msg_p5jXN8AQM9LWM0D4loKWxJek"
_TS = 1614265330
_BODY = b'{"test": 2432232314}'
_SIG = "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


def test_reference_vector() -> None:
    assert signature_header(_MSG_ID, _TS, _BODY, [_KEY]) == _SIG


def test_one_signature_per_active_secret() -> None:
    header = signature_header(_MSG_ID, _TS, _BODY, [_KEY, b"\x01" * 32])
    first, second = header.split(" ")
    assert first == _SIG
    assert second.startswith("v1,")
    assert second != first


@pytest.mark.parametrize(
    ("msg_id", "ts", "body"),
    [("msg_other", _TS, _BODY), (_MSG_ID, _TS + 1, _BODY), (_MSG_ID, _TS, _BODY + b" ")],
)
def test_id_timestamp_and_body_are_all_signed(msg_id: str, ts: int, body: bytes) -> None:
    assert signature_header(msg_id, ts, body, [_KEY]) != _SIG


def test_no_secret_is_an_error() -> None:
    with pytest.raises(ValueError, match="secret"):
        signature_header(_MSG_ID, _TS, _BODY, [])
