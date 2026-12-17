"""Inbound webhook sender verification (FR-INB-02).

Supports two schemes:
- `standard_v1`: Standard Webhooks (`webhook-id`, `webhook-timestamp`, `webhook-signature`
  with `v1,<base64>` HMAC-SHA256 over `{webhook-id}.{webhook-timestamp}.` + raw body).
  Timestamps older or newer than 5 minutes are rejected with 401.
- `hmac_sha256`: raw-body HMAC-SHA256 verified against a configured header (`hex` or
  `base64`, optionally prefixed with `sha256=`), deduplicated by a hash of the signed body
  (sender ID headers are unsigned). If a `webhook-timestamp` /
  `x-webhook-timestamp` header is present, it must also be within 5 minutes.
"""

import base64
import hashlib
import hmac
from datetime import datetime

from webhooks.core.errors import UnauthenticatedError
from webhooks.domain.inbound import MAX_TIMESTAMP_SKEW, SCHEME_HMAC_SHA256, SCHEME_STANDARD_V1


def _lower_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k.lower(): v for k, v in headers.items()}


def _check_timestamp(raw_ts: str | None, now: datetime) -> int:
    if raw_ts is None or not raw_ts.strip():
        raise UnauthenticatedError("Missing webhook timestamp.")
    try:
        ts = int(raw_ts.strip())
    except ValueError:
        raise UnauthenticatedError("Malformed webhook timestamp.") from None
    skew = abs(int(now.timestamp()) - ts)
    if skew > int(MAX_TIMESTAMP_SKEW.total_seconds()):
        raise UnauthenticatedError("Webhook timestamp is outside the 5-minute window.")
    return ts


class HmacInboundVerifier:
    def verify(
        self,
        scheme: str,
        *,
        header_name: str | None,
        encoding: str | None,
        secret: bytes,
        headers: dict[str, str],
        raw_body: bytes,
        now: datetime,
    ) -> str | None:
        lowered = _lower_headers(headers)
        if scheme == SCHEME_STANDARD_V1:
            return self._verify_standard_v1(secret, lowered, raw_body, now)
        if scheme == SCHEME_HMAC_SHA256:
            return self._verify_hmac_sha256(
                header_name or "", encoding or "hex", secret, lowered, raw_body, now
            )
        raise UnauthenticatedError("Unsupported verification scheme.")

    def _verify_standard_v1(
        self, secret: bytes, headers: dict[str, str], raw_body: bytes, now: datetime
    ) -> str:
        msg_id = headers.get("webhook-id", "").strip()
        if not msg_id or len(msg_id) > 200 or "." in msg_id:
            raise UnauthenticatedError("Missing or invalid webhook-id.")
        ts = _check_timestamp(headers.get("webhook-timestamp"), now)
        sig_header = headers.get("webhook-signature", "").strip()
        if not sig_header:
            raise UnauthenticatedError("Missing webhook-signature.")
        signed = f"{msg_id}.{ts}.".encode() + raw_body
        expected = base64.b64encode(hmac.new(secret, signed, hashlib.sha256).digest()).decode()
        for part in sig_header.split():
            version, sep, value = part.partition(",")
            if (
                sep
                and version == "v1"
                and hmac.compare_digest(value.encode("latin-1"), expected.encode())
            ):
                return msg_id
        raise UnauthenticatedError("Invalid webhook signature.")

    def _verify_hmac_sha256(
        self,
        header_name: str,
        encoding: str,
        secret: bytes,
        headers: dict[str, str],
        raw_body: bytes,
        now: datetime,
    ) -> str | None:
        raw_ts = headers.get("webhook-timestamp") or headers.get("x-webhook-timestamp")
        if raw_ts is not None:
            _check_timestamp(raw_ts, now)
        provided = headers.get(header_name.lower(), "").strip()
        if not provided:
            raise UnauthenticatedError("Missing signature header.")
        digest = hmac.new(secret, raw_body, hashlib.sha256).digest()
        if encoding == "hex":
            candidate = provided[7:] if provided.lower().startswith("sha256=") else provided
            expected = digest.hex()
            ok = hmac.compare_digest(candidate.lower().encode("latin-1"), expected.encode())
        else:
            candidate = provided[7:] if provided.lower().startswith("sha256=") else provided
            expected = base64.b64encode(digest).decode()
            ok = hmac.compare_digest(candidate.encode("latin-1"), expected.encode())
        if not ok:
            raise UnauthenticatedError("Invalid webhook signature.")
        # Only the body is signed: an unsigned ID header could be swapped to replay it (T38).
        return hashlib.sha256(raw_body).hexdigest()
