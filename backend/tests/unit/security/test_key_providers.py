"""FR-SEC-06: the OpenBao Transit provider, the 5-minute unwrapped-key cache and the key ring."""

import base64
import json

import httpx
import pytest

from webhooks.core.errors import KeyProviderUnavailableError, SecretUnsealError
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.cache import CachingKeyProvider, KeyRing
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.key_provider.openbao import OpenBaoKeyProvider


def _bao(handler: httpx.MockTransport) -> OpenBaoKeyProvider:
    return OpenBaoKeyProvider(
        "http://bao:8200", "tok", "webhooks", httpx.AsyncClient(transport=handler)
    )


def _transit(request: httpx.Request) -> httpx.Response:
    assert request.headers["x-vault-token"] == "tok"
    body = json.loads(request.content)
    if request.url.path == "/v1/transit/encrypt/webhooks":
        return httpx.Response(200, json={"data": {"ciphertext": "vault:v1:" + body["plaintext"]}})
    assert request.url.path == "/v1/transit/decrypt/webhooks"
    return httpx.Response(200, json={"data": {"plaintext": body["ciphertext"][9:]}})


async def test_openbao_wraps_and_unwraps_through_transit() -> None:
    bao = _bao(httpx.MockTransport(_transit))
    wrapped = await bao.wrap(b"k" * 32)
    assert wrapped.startswith(b"vault:v1:")
    assert await bao.unwrap(wrapped, "openbao:webhooks") == b"k" * 32
    with pytest.raises(ValueError, match="not loaded"):
        await bao.unwrap(wrapped, "local:abc")


@pytest.mark.parametrize("status", [500, 503])
async def test_openbao_down_is_unavailable_not_an_error(status: int) -> None:
    bao = _bao(httpx.MockTransport(lambda r: httpx.Response(status)))
    with pytest.raises(KeyProviderUnavailableError):
        await bao.wrap(b"k" * 32)


async def test_openbao_unreachable_is_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(KeyProviderUnavailableError):
        await _bao(httpx.MockTransport(refuse)).unwrap(b"vault:v1:x", "openbao:webhooks")


async def test_cache_serves_unwrapped_keys_for_five_minutes_only() -> None:
    calls = []
    now = [0.0]

    def counting(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _transit(request)

    cache = CachingKeyProvider(_bao(httpx.MockTransport(counting)), clock=lambda: now[0])
    wrapped = base64.b64encode(b"k" * 32)
    wrapped = b"vault:v1:" + wrapped
    assert await cache.unwrap(wrapped, cache.key_id) == b"k" * 32
    now[0] = 299.0
    assert await cache.unwrap(wrapped, cache.key_id) == b"k" * 32
    assert len(calls) == 1  # served from memory
    now[0] = 301.0
    await cache.unwrap(wrapped, cache.key_id)
    assert len(calls) == 2  # expired: asked again


async def test_key_ring_wraps_with_the_primary_and_opens_old_local_keys() -> None:
    local = LocalKeyProvider(bytes(32))
    old = await local.wrap(b"d" * 32)
    ring = KeyRing(_bao(httpx.MockTransport(_transit)), [local])
    assert ring.key_id == "openbao:webhooks"
    assert await ring.unwrap(old, local.key_id) == b"d" * 32
    assert (await ring.wrap(b"n" * 32)).startswith(b"vault:")


async def test_cached_keys_report_readiness_until_ttl_expires_and_unloaded_key_raises() -> None:
    now = [0.0]
    cache = CachingKeyProvider(_bao(httpx.MockTransport(_transit)), clock=lambda: now[0])
    assert cache.has_cached_keys() is False
    wrapped = b"vault:v1:" + base64.b64encode(b"k" * 32)
    await cache.unwrap(wrapped, cache.key_id)
    assert cache.has_cached_keys() is True
    now[0] = 301.0
    assert cache.has_cached_keys() is False

    # Sealing with one LocalKeyProvider and opening with another raises SecretUnsealError.
    sealed = await EnvelopeCipher(LocalKeyProvider(b"\x01" * 32)).seal(b"secret", b"ctx")
    other = EnvelopeCipher(LocalKeyProvider(b"\x02" * 32))
    with pytest.raises(SecretUnsealError):
        await other.open(sealed, b"ctx")
