"""FR-SEC-08: signed `mldsa65` fixtures from the platform's signer for spec-based verifiers."""

import json
import time

from webhooks.domain.secrets import format_public_key
from webhooks.security.signing import new_mldsa65_key, signature_header

_ID = "msg_2pXc9mldsa65"
_EP = "ep_mldsa65"
_BODY = '{"type": "invoice.paid", "timestamp": "2026-12-17T10:00:00Z", "data": {"note": "café ✓"}}'


def _case(
    name: str, public: bytes, seeds: list[bytes], body: str, endpoint: str, valid: bool
) -> dict[str, object]:
    ts = int(time.time())
    return {
        "name": name,
        "endpoint_id": endpoint,
        "public_key": format_public_key(public),
        "headers": {
            "webhook-id": _ID,
            "webhook-timestamp": str(ts),
            "webhook-signature": signature_header(
                _ID, ts, _BODY.encode(), [], mldsa65_seeds=seeds, endpoint_id=_EP
            ),
        },
        "body": body,
        "valid": valid,
    }


def main() -> None:
    (seed, public), (old, _), (_, other) = (new_mldsa65_key() for _ in range(3))
    cases = [
        _case("one key", public, [seed], _BODY, _EP, valid=True),
        _case("rotation: two signatures", public, [old, seed], _BODY, _EP, valid=True),
        _case("tampered body", public, [seed], _BODY.replace("café", "cafe"), _EP, valid=False),
        _case("other endpoint", public, [seed], _BODY, "ep_other", valid=False),
        _case("wrong key", other, [seed], _BODY, _EP, valid=False),
    ]
    print(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
