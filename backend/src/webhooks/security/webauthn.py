"""Passkeys (FR-AUTH-02) through the `webauthn` library; nothing here is hand-rolled crypto.

The relying party is the dashboard's public origin (WEBHOOK_PUBLIC_URL): its host name is
the RP ID. Login uses discoverable credentials, so the browser offers the user's passkeys
without an email being typed first. User verification (PIN or biometric) is required.
"""

import json
from typing import Any
from urllib.parse import urlsplit

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

RP_NAME = "Webhook platform"


class WebAuthnPasskeys:
    def __init__(self, public_url: str) -> None:
        self._origin = public_url.rstrip("/")
        self._rp_id = urlsplit(self._origin).hostname or "localhost"

    def registration_options(
        self, user_id: str, email: str, existing: list[bytes]
    ) -> tuple[bytes, dict[str, Any]]:
        options = generate_registration_options(
            rp_id=self._rp_id,
            rp_name=RP_NAME,
            user_id=user_id.encode(),
            user_name=email,
            exclude_credentials=[PublicKeyCredentialDescriptor(id=c) for c in existing],
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
        )
        return options.challenge, json.loads(options_to_json(options))

    def verify_registration(
        self, credential: dict[str, Any], challenge: bytes
    ) -> tuple[bytes, bytes, int]:
        """(credential ID, public key, sign count); raises ValueError if it does not verify."""
        try:
            done = verify_registration_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=self._rp_id,
                expected_origin=self._origin,
                require_user_verification=True,
            )
        except Exception as exc:  # the library raises several types; callers need one
            raise ValueError("passkey registration did not verify") from exc
        return done.credential_id, done.credential_public_key, done.sign_count

    def authentication_options(self) -> tuple[bytes, dict[str, Any]]:
        options = generate_authentication_options(
            rp_id=self._rp_id, user_verification=UserVerificationRequirement.REQUIRED
        )
        return options.challenge, json.loads(options_to_json(options))

    @staticmethod
    def credential_id(credential: dict[str, Any]) -> bytes:
        try:
            return base64url_to_bytes(str(credential["rawId"]))
        except Exception as exc:
            raise ValueError("credential has no valid rawId") from exc

    def verify_authentication(
        self, credential: dict[str, Any], challenge: bytes, public_key: bytes, sign_count: int
    ) -> int:
        """The new sign count; raises ValueError if it does not verify (or was cloned)."""
        try:
            done = verify_authentication_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=self._rp_id,
                expected_origin=self._origin,
                credential_public_key=public_key,
                credential_current_sign_count=sign_count,
                require_user_verification=True,
            )
        except Exception as exc:
            raise ValueError("passkey assertion did not verify") from exc
        return done.new_sign_count
