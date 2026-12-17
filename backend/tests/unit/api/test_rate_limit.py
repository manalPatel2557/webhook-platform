"""FR-OPS-05: which buckets a request counts against; tokens never appear in a bucket name."""

import secrets

from starlette.requests import Request

from webhooks.api.rate_limit import buckets
from webhooks.core.ids import new_id
from webhooks.domain.api_keys import format_key


def _request(path: str, headers: dict[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": path,
            "query_string": b"",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": ("203.0.113.9", 1234),
        }
    )


def test_api_key_bucket_is_the_key_id_not_the_secret() -> None:
    key_id, secret = new_id("key"), secrets.token_urlsafe(32)
    auth = {"Authorization": f"Bearer {format_key(key_id, secret)}"}
    names = [b for b, _ in buckets(_request("/v1/apps/x/messages", auth))]
    assert names == ["ip:203.0.113.9", f"key:{key_id}"]
    assert not any(secret in n for n in names)


def test_sign_in_has_its_own_small_limit_and_sessions_are_hashed() -> None:
    found = dict(buckets(_request("/v1/auth/login", {})))
    assert found["auth:203.0.113.9"] == 20
    session = buckets(_request("/v1/apps", {"Authorization": "Bearer whs_abcdef"}))
    assert session[1][0].startswith("tok:")
    assert "whs_abcdef" not in session[1][0]


def test_inbound_source_has_its_own_bucket() -> None:
    source_id = new_id("inb")
    found = dict(buckets(_request(f"/v1/in/{source_id}", {})))
    assert found[f"inb:{source_id}"] == 600
    assert found["ip:203.0.113.9"] == 600


def test_an_empty_client_host_shares_the_unknown_bucket() -> None:
    request = _request("/v1/auth/login", {})
    request.scope["client"] = ("", 0)  # proxy headers gave no address (defect 3)
    assert dict(buckets(request))["auth:unknown"] == 20
