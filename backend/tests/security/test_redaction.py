"""Captured response bodies are redacted and capped (FR-LOG-02, DR-05, T15)."""

import json

import pytest

from webhooks.security.redaction import MASK, MAX_BYTES, redact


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
            b"echo whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw back",
            "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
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
