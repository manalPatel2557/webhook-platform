"""Captured response bodies are redacted and capped (FR-LOG-02, DR-05, T15)."""

import json

import pytest

from webhooks.security.redaction import MASK, MAX_BYTES, redact, redact_headers


@pytest.mark.parametrize(
    ("body", "secret"),
    [
        (b"Authorization: Bearer abc", "abc"),  # the C.5 acceptance case
        (b"you sent authorization=Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
        (b"password=hunter2&user=ann", "hunter2"),
        (b'{"error": "bad", "api_key": "k-123", "detail": {"Token": "t-9"}}', "k-123"),
        (b'{"nested": [{"client_secret": "s3"}]}', "s3"),
        (b'{"cut off": "here", "access_token": "zz9', "zz9"),  # truncated JSON
        (
            b"echo whsec_TEST-ONLY-not-a-real-secret back",
            "whsec_TEST-ONLY-not-a-real-secret",
        ),
        (b"jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln here", "eyJhbGciOiJIUzI1NiJ9"),
        (b"stripe key sk_live_51Habcdefgh", "sk_live_51Habcdefgh"),
    ],
)
def test_credentials_are_replaced(body: bytes, secret: str) -> None:
    excerpt = redact(body)
    assert secret not in excerpt
    assert MASK in excerpt


def test_json_keeps_harmless_fields() -> None:
    excerpt = json.loads(redact(b'{"status": "ok", "password": "p", "count": 3}'))
    assert excerpt == {"status": "ok", "password": MASK, "count": 3}


def test_plain_text_passes_unchanged() -> None:
    assert redact(b"Thanks, received order 42") == "Thanks, received order 42"


def test_excerpt_stays_within_4_kb_even_when_masks_grow_it() -> None:
    body = b"token=a " * 1000  # each 1-byte value grows into a 10-byte mask
    excerpt = redact(body)
    assert len(excerpt.encode()) <= MAX_BYTES
    assert "token=a " not in excerpt


def test_bad_utf8_and_a_cut_multibyte_character_are_safe() -> None:
    excerpt = redact(b"\xff\xfe ok " + "é".encode() * 3000)
    assert len(excerpt.encode()) <= MAX_BYTES
    excerpt.encode()  # valid UTF-8 for the text column


def test_redact_headers_keeps_only_allowlist_and_redacts_secrets() -> None:
    raw = [
        ("Set-Cookie", "session=secret-cookie"),
        ("Authorization", "Bearer abc"),
        ("X-Request-Id", "req_1 token=s3cr3t"),
        ("Content-Type", "application/json"),
        ("Retry-After", "60"),
        ("Retry-After", "120"),
    ]
    stored = redact_headers(raw)
    assert stored is not None
    parsed = json.loads(stored)
    assert set(parsed) == {"x-request-id", "content-type", "retry-after"}
    assert "s3cr3t" not in parsed["x-request-id"]
    assert MASK in parsed["x-request-id"]
    assert parsed["retry-after"] == "60, 120"
    assert redact_headers([("Set-Cookie", "sid=1"), ("X-Custom", "x")]) is None


def test_redact_headers_caps_at_4_kb() -> None:
    stored = redact_headers([("X-Request-Id", "é" * 3000), ("Content-Type", "text/plain")])
    assert stored is not None
    assert len(stored.encode()) <= MAX_BYTES
    assert json.loads(stored)["content-type"] == "text/plain"
