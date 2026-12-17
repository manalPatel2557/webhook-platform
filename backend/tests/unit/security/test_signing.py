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


def test_v2a_verifies_with_the_public_key_over_the_hashed_content() -> None:
    """FR-SEC-07: ed25519 over SHA-256 of `{endpoint}.{id}.{ts}.` + body."""
    import hashlib

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    from webhooks.security.signing import new_ed25519_key

    seed, public = new_ed25519_key()
    header = signature_header(_MSG_ID, _TS, _BODY, [_KEY], ed25519_seeds=[seed], endpoint_id="ep_1")
    v1, v2a = header.split(" ")
    assert v1 == _SIG
    assert v2a.startswith("v2a,")
    digest = hashlib.sha256(f"ep_1.{_MSG_ID}.{_TS}.".encode() + _BODY).digest()
    Ed25519PublicKey.from_public_bytes(public).verify(base64.b64decode(v2a[4:]), digest)


def test_v2a_alone_is_enough_to_sign() -> None:
    from webhooks.security.signing import new_ed25519_key

    seed, _ = new_ed25519_key()
    assert signature_header(_MSG_ID, _TS, _BODY, [], ed25519_seeds=[seed]).startswith("v2a,")


def test_mldsa65_signs_and_coexists_with_v1() -> None:
    """FR-SEC-08: FIPS 204 ML-DSA-65 signs SHA-256 of `{endpoint}.{id}.{ts}.` + body."""
    import hashlib

    from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey

    from webhooks.security.signing import new_mldsa65_key

    seed, public = new_mldsa65_key()
    assert len(seed) == 32
    assert len(public) == 1952
    header = signature_header(
        _MSG_ID, _TS, _BODY, [_KEY], mldsa65_seeds=[seed], endpoint_id="ep_pq"
    )
    v1, pq = header.split(" ")
    assert v1 == _SIG
    assert pq.startswith("mldsa65,")
    digest = hashlib.sha256(f"ep_pq.{_MSG_ID}.{_TS}.".encode() + _BODY).digest()
    MLDSA65PublicKey.from_public_bytes(public).verify(base64.b64decode(pq[8:]), digest)
