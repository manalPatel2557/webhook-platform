"""NFR-COMP-01: signed fixtures from the platform's own signer, for the official verifiers.

Prints a JSON list of cases. Each verifier (verify.py, verify.mjs, verify.go) checks every
case with the official Standard Webhooks library and expects `valid`. Secrets are random on
each run and timestamps are now, so nothing secret is committed and the 5-minute tolerance
of the libraries holds. Run: python tests/contract/generate.py > fixtures.json
"""

import json
import secrets
import time

from webhooks.domain.secrets import SECRET_BYTES, format_secret
from webhooks.security.signing import signature_header

_ID = "msg_2pXc9contract"
# non-ASCII and spacing prove the exact body bytes are signed, not a re-serialisation (DB-07)
_BODY = '{"type": "invoice.paid", "timestamp": "2026-12-14T10:00:00Z", "data": {"note": "café ✓"}}'


def _case(name: str, key: bytes, keys: list[bytes], ts: int, body: str, valid: bool) -> dict:
    return {
        "name": name,
        "secret": format_secret(key),
        "headers": {
            "webhook-id": _ID,
            "webhook-timestamp": str(ts),
            "webhook-signature": signature_header(_ID, ts, _BODY.encode(), keys),
        },
        "body": body,
        "valid": valid,
    }


def main() -> None:
    key, old, other = (secrets.token_bytes(SECRET_BYTES) for _ in range(3))
    now = int(time.time())
    cases = [
        _case("one secret", key, [key], now, _BODY, valid=True),
        _case("rotation: two signatures", key, [old, key], now, _BODY, valid=True),
        # FR-DEL-01: a retry keeps webhook-id, gets a new timestamp, and still verifies
        _case("retry: same id, earlier timestamp", key, [key], now - 60, _BODY, valid=True),
        _case("tampered body", key, [key], now, _BODY.replace("café", "cafe"), valid=False),
        _case("wrong secret", other, [key], now, _BODY, valid=False),
    ]
    print(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
