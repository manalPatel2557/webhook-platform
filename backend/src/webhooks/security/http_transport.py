"""The one outbound HTTP client (FR-END-02, FR-DEL-02, FR-DEL-09, NFR-SEC-07, C.8.8).

The request goes to the IP address the SSRF guard just checked, so the name is never resolved
a second time (no DNS rebinding). When `egress_proxy_url` is set, workers forward via mutual
TLS to the isolated egress proxy, which re-runs SsrfGuard and sends directly.
"""

import asyncio
import base64
import ssl
import time
from typing import Any

import httpx

from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.security.redaction import MAX_BYTES, redact, redact_headers

TIMEOUT = 15.0  # seconds, the whole request (FR-DEL-02)


def _failure(error: BaseException) -> ErrorClass:
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return ErrorClass.TIMEOUT
    cause: BaseException | None = error
    while cause is not None:  # httpx wraps the ssl error in a ConnectError
        if isinstance(cause, ssl.SSLError):
            return ErrorClass.TLS
        cause = cause.__cause__ or cause.__context__
    return ErrorClass.CONNECT


class PinnedTransport:
    def __init__(
        self,
        *,
        timeout: float = TIMEOUT,
        verify: ssl.SSLContext | None = None,
        egress_proxy_url: str | None = None,
        egress_ssl: ssl.SSLContext | None = None,
    ) -> None:
        self._timeout = timeout
        self._verify = verify or ssl.create_default_context()
        self._proxy_url = egress_proxy_url.rstrip("/") if egress_proxy_url else None
        self._egress_ssl = egress_ssl

    async def post(
        self, url: str, address: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        if self._proxy_url is not None:
            return await self._post_via_proxy(url, headers, body, capture=capture)
        target = httpx.URL(url)
        pinned = target.copy_with(host=address)
        headers = {**headers, "host": target.netloc.decode("ascii")}
        began = time.monotonic()
        async with httpx.AsyncClient(
            verify=self._verify, trust_env=False, follow_redirects=False, timeout=self._timeout
        ) as client:
            try:
                async with asyncio.timeout(self._timeout):
                    async with client.stream(
                        "POST",
                        pinned,
                        headers=headers,
                        content=body,
                        extensions={"sni_hostname": target.host},
                    ) as response:
                        status = response.status_code
                        retry_after = tuple(response.headers.get_list("retry-after"))
                        date = response.headers.get("date")
                        response_headers = redact_headers(response.headers.multi_items())
                        excerpt = await _excerpt(response) if capture else None
            except (httpx.HTTPError, TimeoutError, OSError) as error:
                return Outcome(_ms(began), _failure(error))
        if 200 <= status < 300:
            error_class = None
        elif 300 <= status < 400:
            error_class = ErrorClass.REDIRECT
        else:
            error_class = ErrorClass.HTTP
        return Outcome(
            _ms(began), error_class, status, retry_after, date, excerpt, response_headers
        )

    async def _post_via_proxy(
        self, url: str, headers: dict[str, str], body: bytes, *, capture: bool
    ) -> Outcome:
        began = time.monotonic()
        payload = {
            "url": url,
            "headers": headers,
            "body_b64": base64.b64encode(body).decode(),
            "capture": capture,
        }
        verify: bool | ssl.SSLContext = self._egress_ssl if self._egress_ssl else self._verify
        async with httpx.AsyncClient(
            verify=verify, trust_env=False, follow_redirects=False, timeout=self._timeout + 2.0
        ) as client:
            try:
                async with asyncio.timeout(self._timeout + 2.0):
                    resp = await client.post(f"{self._proxy_url}/forward", json=payload)
            except (httpx.HTTPError, TimeoutError, OSError) as error:
                return Outcome(_ms(began), _failure(error))
        if resp.status_code != 200:  # the proxy always answers 200; anything else is not its reply
            return Outcome(_ms(began), ErrorClass.CONNECT)
        return _proxy_outcome(resp, began)


class EgressResolver:
    """The SSRF guard's resolver for a service with no route to public DNS (NFR-SEC-07): the
    egress proxy looks the name up. The guard still judges the addresses itself."""

    def __init__(self, proxy_url: str, ssl_context: ssl.SSLContext | None) -> None:
        # kept open between lookups, but for less than uvicorn's 5 s: never a connection it closed
        self._client = httpx.AsyncClient(
            base_url=proxy_url,
            verify=ssl_context or ssl.create_default_context(),
            trust_env=False,
            timeout=5.0,
            limits=httpx.Limits(keepalive_expiry=2.0),
        )

    async def __call__(self, host: str, port: int) -> list[str]:
        try:
            resp = await self._client.post("/resolve", json={"host": host, "port": port})
            resp.raise_for_status()
        except httpx.HTTPError as error:  # what the guard treats as "does not resolve"
            raise OSError("egress proxy lookup failed") from error
        return [str(a) for a in resp.json()["addresses"]]


def serialize_outcome(outcome: Outcome) -> dict[str, Any]:
    return {
        "latency_ms": outcome.latency_ms,
        "error": outcome.error.value if outcome.error else None,
        "status_code": outcome.status_code,
        "retry_after": list(outcome.retry_after),
        "date": outcome.response_date,
        "excerpt": outcome.excerpt,
        "response_headers": outcome.response_headers,
    }


def _proxy_outcome(resp: httpx.Response, began: float) -> Outcome:
    """Read the egress proxy's reply (the shape `serialize_outcome` writes). A reply that is not
    that shape, or that claims success without a 2xx status, is a transport failure, never a
    delivery: otherwise a wrong path or a box in front of the proxy marks the job delivered
    (P1-01)."""
    try:
        data = resp.json()
        err = ErrorClass(data["error"]) if data["error"] is not None else None
        status = data["status_code"]
        latency = data.get("latency_ms")
        retry_after = tuple(str(v) for v in data.get("retry_after") or ())
        date, excerpt, headers = (data.get(k) for k in ("date", "excerpt", "response_headers"))
    except (ValueError, KeyError, TypeError, AttributeError):  # not JSON, not an object, ...
        return Outcome(_ms(began), ErrorClass.CONNECT)
    if err is None and not (type(status) is int and 200 <= status < 300):
        return Outcome(_ms(began), ErrorClass.CONNECT)
    if any(t is not None and not isinstance(t, str) for t in (date, excerpt, headers)):
        return Outcome(_ms(began), ErrorClass.CONNECT)
    return Outcome(
        latency if type(latency) is int else _ms(began),
        err,
        status if type(status) is int else None,
        retry_after,
        date,
        excerpt,
        headers,
    )


async def _excerpt(response: httpx.Response) -> str | None:
    raw = b""
    try:
        async for chunk in response.aiter_bytes():
            raw += chunk
            if len(raw) >= MAX_BYTES:
                break
    except httpx.HTTPError:
        return None
    return redact(raw)


def _ms(began: float) -> int:
    return round((time.monotonic() - began) * 1000)
