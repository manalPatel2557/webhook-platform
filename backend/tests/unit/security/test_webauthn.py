"""FR-AUTH-02: the passkey adapter asks for discoverable credentials with user verification,
for the dashboard's own RP ID, and turns every library failure into ValueError."""

import base64

import pytest

from webhooks.security.webauthn import WebAuthnPasskeys

PASSKEYS = WebAuthnPasskeys("https://dash.example.com/")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def test_registration_options_require_a_passkey_with_user_verification() -> None:
    challenge, options = PASSKEYS.registration_options("usr_1", "a@example.com", [b"old"])
    assert options["rp"]["id"] == "dash.example.com"
    assert options["challenge"] == _b64url(challenge)
    selection = options["authenticatorSelection"]
    assert (selection["residentKey"], selection["userVerification"]) == ("required", "required")
    assert [c["id"] for c in options["excludeCredentials"]] == [_b64url(b"old")]


def test_authentication_options_need_no_email_and_require_user_verification() -> None:
    challenge, options = PASSKEYS.authentication_options()
    assert options["rpId"] == "dash.example.com"
    assert options["challenge"] == _b64url(challenge)
    assert options["userVerification"] == "required"
    assert options.get("allowCredentials", []) == []  # discoverable: the browser offers them


def test_credential_id_decodes_raw_id_or_refuses() -> None:
    assert PASSKEYS.credential_id({"rawId": _b64url(b"\x01\x02")}) == b"\x01\x02"
    with pytest.raises(ValueError, match="rawId"):
        PASSKEYS.credential_id({})


def test_a_forged_response_is_a_value_error() -> None:
    forged = {"id": "x", "rawId": "x", "type": "public-key", "response": {}}
    with pytest.raises(ValueError, match="registration did not verify"):
        PASSKEYS.verify_registration(forged, b"challenge")
    with pytest.raises(ValueError, match="assertion did not verify"):
        PASSKEYS.verify_authentication(forged, b"challenge", b"key", 0)
