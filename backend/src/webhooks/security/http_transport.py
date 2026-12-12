"""The one outbound HTTP client (FR-END-02, FR-DEL-02, FR-DEL-09, C.8.8).

The request goes to the IP address the SSRF guard just checked, so the name is never resolved
a second time (no DNS rebinding). The Host header, TLS SNI and certificate check still use the
URL's own host name. Redirects are not followed, environment proxies are ignored, and the
whole request has 15 seconds. The response body is never read; closing the stream drops it.
"""

import asyncio
import ssl
import time

import httpx

from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass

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
    def __init__(self, *, timeout: float = TIMEOUT, verify: ssl.SSLContext | None = None) -> None:
        self._timeout = timeout
        self._verify = verify or ssl.create_default_context()  # built once: it is slow

    async def post(self, url: str, address: str, headers: dict[str, str], body: bytes) -> Outcome:
        target = httpx.URL(url)
        pinned = target.copy_with(host=address)
        headers = {**headers, "host": target.netloc.decode("ascii")}
        began = time.monotonic()
        # shortcut: a new client per attempt, because a shared pool keys connections by IP
        # and could reuse one opened for another host name; pool per (IP, host) if TLS cost bites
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
            except (httpx.HTTPError, TimeoutError, OSError) as error:
                return Outcome(_ms(began), _failure(error))
        if 200 <= status < 300:
            error_class = None
        elif 300 <= status < 400:
            error_class = ErrorClass.REDIRECT
        else:
            error_class = ErrorClass.HTTP
        return Outcome(_ms(began), error_class, status, retry_after, date)


def _ms(began: float) -> int:
    return round((time.monotonic() - began) * 1000)
