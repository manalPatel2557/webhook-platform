"""Worker side of sealed custom headers (FR-END-08) and sealed bodies (FR-SEC-05): opened
outside any transaction and sent; the platform's headers win. API side: api/test_endpoint_headers.py
and api/test_payload_encryption.py."""

import json

import asyncpg

from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import body_context, headers_context

from .conftest import CIPHER, FakeTransport, Shop, _signed_endpoint, _worker


async def test_custom_headers_and_a_sealed_body_are_opened_and_sent(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _signed_endpoint(owner, shop)
    custom = {"authorization": "Bearer t0ken", "x-team": "billing"}
    headers = await CIPHER.seal(json.dumps(custom).encode(), headers_context(shop.tenant, endpoint))
    await owner.execute(
        "UPDATE endpoints SET header_names = $2, headers_ciphertext = $3, headers_nonce = $4,"
        " headers_wrapped_key = $5, headers_key_id = $6 WHERE id = $1",
        endpoint,
        sorted(custom),
        headers.ciphertext,
        headers.nonce,
        headers.wrapped_data_key,
        headers.data_key_id,
    )
    body = await CIPHER.seal(b"{}", body_context(shop.tenant, shop.message))
    await owner.execute(
        "UPDATE messages SET body = $2, body_nonce = $3, body_wrapped_key = $4,"
        " body_key_id = $5 WHERE id = $1",
        shop.message,
        body.ciphertext,
        body.nonce,
        body.wrapped_data_key,
        body.data_key_id,
    )

    transport = FakeTransport()
    w = _worker(uow, transport=transport)
    [lease] = await w.claim(shop.tenant)
    assert await w.deliver(lease)

    [(_, _, sent_headers, sent_body)] = transport.sent
    assert sent_body == b"{}"  # the plaintext, byte for byte (DB-07)
    assert sent_headers["authorization"] == "Bearer t0ken"
    assert sent_headers["x-team"] == "billing"
    assert sent_headers["content-type"] == "application/json"


async def test_a_sealed_body_must_be_16_bytes_longer_than_its_size(
    owner: asyncpg.Connection, shop: Shop
) -> None:
    """The size check of migration 0010: body_size stays the plaintext size."""
    try:
        await owner.execute(
            "UPDATE messages SET body_nonce = '\\x00', body_wrapped_key = '\\x00',"
            " body_key_id = 'k' WHERE id = $1",
            shop.message,
        )
    except asyncpg.CheckViolationError:
        return
    raise AssertionError("a sealed body without its GCM tag was accepted")
