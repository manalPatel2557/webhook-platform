"""FR-INB-02: inbound webhook signature and timestamp verification."""

import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest

from webhooks.core.errors import UnauthenticatedError
from webhooks.domain.inbound import SCHEME_HMAC_SHA256, SCHEME_STANDARD_V1
from webhooks.security.inbound import HmacInboundVerifier

NOW = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
VERIFIER = HmacInboundVerifier()
SECRET = b"0123456789abcdef0123456789abcdef"
BODY = b'{"event":"paid","amount":100}'


def _v1_sig(msg_id: str, ts: int, body: bytes = BODY, secret: bytes = SECRET) -> str:
    signed = f"{msg_id}.{ts}.".encode() + body
    return "v1," + base64.b64encode(hmac.new(secret, signed, hashlib.sha256).digest()).decode()


def test_standard_v1_valid_and_rotated_headers() -> None:
    ts = int(NOW.timestamp())
    headers = {
        "Webhook-Id": "msg_abc",
        "Webhook-Timestamp": str(ts),
        "Webhook-Signature": f"v1,wrong {_v1_sig('msg_abc', ts)}",
    }
    assert (
        VERIFIER.verify(
            SCHEME_STANDARD_V1,
            header_name=None,
            encoding=None,
            secret=SECRET,
            headers=headers,
            raw_body=BODY,
            now=NOW,
        )
        == "msg_abc"
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"webhook-id": "msg_1", "webhook-timestamp": str(int(NOW.timestamp()))},
        {
            "webhook-id": "msg_1",
            "webhook-timestamp": str(int(NOW.timestamp())),
            "webhook-signature": "v1,invalid",
        },
        {
            "webhook-id": "msg_1",
            "webhook-timestamp": str(int((NOW - timedelta(minutes=6)).timestamp())),
            "webhook-signature": _v1_sig("msg_1", int((NOW - timedelta(minutes=6)).timestamp())),
        },
        {
            "webhook-id": "msg_1",
            "webhook-timestamp": str(int((NOW + timedelta(minutes=6)).timestamp())),
            "webhook-signature": _v1_sig("msg_1", int((NOW + timedelta(minutes=6)).timestamp())),
        },
        {
            "webhook-id": "msg_1",
            "webhook-timestamp": "not-an-int",
            "webhook-signature": "v1,abc",
        },
    ],
)
def test_standard_v1_rejects_unsigned_bad_and_stale(headers: dict[str, str]) -> None:
    with pytest.raises(UnauthenticatedError):
        VERIFIER.verify(
            SCHEME_STANDARD_V1,
            header_name=None,
            encoding=None,
            secret=SECRET,
            headers=headers,
            raw_body=BODY,
            now=NOW,
        )


def test_hmac_sha256_hex_and_base64() -> None:
    digest = hmac.new(SECRET, BODY, hashlib.sha256).digest()
    assert (
        VERIFIER.verify(
            SCHEME_HMAC_SHA256,
            header_name="X-Hub-Signature-256",
            encoding="hex",
            secret=SECRET,
            headers={
                "x-hub-signature-256": f"sha256={digest.hex()}",
                "X-GitHub-Delivery": "deliv_1",
            },
            raw_body=BODY,
            now=NOW,
        )
        == hashlib.sha256(BODY).hexdigest()  # sender ID headers are unsigned (T38)
    )
    assert (
        VERIFIER.verify(
            SCHEME_HMAC_SHA256,
            header_name="X-Sig",
            encoding="base64",
            secret=SECRET,
            headers={"x-sig": base64.b64encode(digest).decode()},
            raw_body=BODY,
            now=NOW,
        )
        == hashlib.sha256(BODY).hexdigest()
    )


def test_hmac_sha256_rejects_wrong_sig_and_stale_timestamp() -> None:
    digest = hmac.new(SECRET, BODY, hashlib.sha256).digest()
    with pytest.raises(UnauthenticatedError):
        VERIFIER.verify(
            SCHEME_HMAC_SHA256,
            header_name="X-Sig",
            encoding="hex",
            secret=SECRET,
            headers={"x-sig": "deadbeef"},
            raw_body=BODY,
            now=NOW,
        )
    with pytest.raises(UnauthenticatedError):
        VERIFIER.verify(
            SCHEME_HMAC_SHA256,
            header_name="X-Sig",
            encoding="hex",
            secret=SECRET,
            headers={
                "x-sig": digest.hex(),
                "webhook-timestamp": str(int((NOW - timedelta(minutes=6)).timestamp())),
            },
            raw_body=BODY,
            now=NOW,
        )


def test_non_ascii_signature_is_401_not_500() -> None:
    for scheme, headers in (
        (SCHEME_HMAC_SHA256, {"x-sig": "sha256=\xe9"}),
        (
            SCHEME_STANDARD_V1,
            {
                "webhook-id": "msg_1",
                "webhook-timestamp": str(int(NOW.timestamp())),
                "webhook-signature": "v1,\xe9",
            },
        ),
    ):
        with pytest.raises(UnauthenticatedError):
            VERIFIER.verify(
                scheme,
                header_name="X-Sig",
                encoding="hex",
                secret=SECRET,
                headers=headers,
                raw_body=BODY,
                now=NOW,
            )
