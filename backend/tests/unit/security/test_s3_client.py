"""Unit tests for pure SigV4 signing and S3 object key formatting (FR-DST-02, FR-OPS-09)."""

import asyncio
from datetime import UTC, datetime

import pytest

from webhooks.domain.endpoints import s3_object_key
from webhooks.security.redaction import MAX_BYTES
from webhooks.security.s3_client import HttpxObjectStorage, sign_v4_headers


def test_s3_object_key_normalizes_prefix_and_utc_date() -> None:
    dt = datetime(2026, 6, 9, 14, 5, tzinfo=UTC)
    assert (
        s3_object_key("/tenant-a/events/", dt, "msg_123")
        == "tenant-a/events/2026/06/09/msg_123.json"
    )
    assert s3_object_key("", dt, "msg_123") == "2026/06/09/msg_123.json"


def test_sigv4_headers_include_expected_auth_and_metadata() -> None:
    dt = datetime(2026, 6, 9, 12, 0, 0, tzinfo=UTC)
    headers = sign_v4_headers(
        "PUT",
        host="s3.example.com",
        canonical_uri="/my-bucket/2026/06/09/msg_1.json",
        region="us-east-1",
        access_key="AKIAEXAMPLE",
        secret_key="secret-key",
        payload=b'{"ok":true}',
        now=dt,
        extra_headers={"x-amz-meta-webhook-id": "msg_1"},
    )
    assert headers["x-amz-date"] == "20260609T120000Z"
    assert "x-amz-content-sha256" in headers
    assert "Credential=AKIAEXAMPLE/20260609/us-east-1/s3/aws4_request" in headers["authorization"]
    assert (
        "SignedHeaders=host;x-amz-content-sha256;x-amz-date;x-amz-meta-webhook-id"
        in headers["authorization"]
    )


async def test_s3_requests_must_be_pinned_and_responses_are_capped() -> None:
    """FR-DST-02: no unpinned S3 call, and an S3 server cannot make us buffer a huge body."""
    big = b"x" * (MAX_BYTES * 4)

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 500 Oops\r\nContent-Length: %d\r\n\r\n" % len(big) + big)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    args = {"bucket": "b", "region": "r", "access_key": "a", "secret_key": "s", "key": "k"}
    try:
        with pytest.raises(ValueError, match="pinned"):
            await HttpxObjectStorage().head_object(f"http://s3.test:{port}", "", **args)
        resp, content = await HttpxObjectStorage()._send(
            "GET", f"http://s3.test:{port}", "127.0.0.1", **args
        )
    finally:
        server.close()
    assert resp.status_code == 500
    assert len(content) == MAX_BYTES
