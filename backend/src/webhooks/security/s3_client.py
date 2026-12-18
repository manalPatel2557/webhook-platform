"""Pure AWS Signature Version 4 S3 client built on httpx (FR-DST-02, FR-OPS-09).

Uses path-style S3 URLs (`{endpoint_url}/{bucket}/{key}`), checks/pins to the resolved IP
from SsrfGuard, never follows redirects, and uses no external S3 SDK (zero cost, contained
inside `webhooks.security` alongside `http_transport.py`). With `egress_proxy_url` set, the
request is signed here and sent by the egress proxy (NFR-SEC-07), which never sees the secret key.
"""

import asyncio
import base64
import hashlib
import hmac
import ssl
import time
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.security.redaction import MAX_BYTES, redact, redact_headers

TIMEOUT = 15.0
MAX_ARCHIVE_BYTES = 1 << 30  # get_object reads whole archives; a truncated one fails its GCM check


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def sign_v4_headers(
    method: str,
    *,
    host: str,
    canonical_uri: str,
    region: str,
    access_key: str,
    secret_key: str,
    payload: bytes,
    now: datetime,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build AWS Signature Version 4 Authorization + x-amz-* headers."""
    utc = now.astimezone(UTC)
    amz_date = utc.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = utc.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(payload).hexdigest()

    headers: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    for k, v in (extra_headers or {}).items():
        headers[k.lower()] = v.strip()

    sorted_names = sorted(headers)
    canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in sorted_names)
    signed_headers = ";".join(sorted_names)
    canonical_request = "\n".join(
        [method, canonical_uri, "", canonical_headers, signed_headers, payload_hash]
    )
    scope = f"{date_stamp}/{region}/s3/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    k_date = _hmac_sha256(f"AWS4{secret_key}".encode(), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, "s3")
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return headers


def _canonical_path(base_path: str, bucket: str, key: str) -> str:
    joined = "/".join(
        part for part in [base_path.strip("/"), bucket.strip("/"), key.lstrip("/")] if part
    )
    return "/" + quote(joined, safe="/-_.~")


class ProxyRefusedError(OSError):
    """The egress proxy did not send the request, or its send failed; `error_class` says why."""

    def __init__(self, error_class: ErrorClass) -> None:
        super().__init__(f"egress proxy: {error_class.value}")
        self.error_class = error_class


def failure_class(error: BaseException) -> ErrorClass:
    if isinstance(error, ProxyRefusedError):
        return error.error_class
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return ErrorClass.TIMEOUT
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, ssl.SSLError):
            return ErrorClass.TLS
        cause = cause.__cause__ or cause.__context__
    return ErrorClass.CONNECT


class HttpxObjectStorage:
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

    async def _send(
        self,
        method: str,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
        body: bytes = b"",
        extra_headers: dict[str, str] | None = None,
        limit: int = MAX_BYTES,
    ) -> tuple[httpx.Response, bytes]:
        if not address:
            raise ValueError("S3 requests must be pinned to an SSRF-checked address")
        base = httpx.URL(endpoint_url)
        path = _canonical_path(base.path, bucket, key)
        target = base.copy_with(path=path, query=None)
        hdrs = sign_v4_headers(
            method,
            host=base.netloc.decode("ascii"),
            canonical_uri=path,
            region=region,
            access_key=access_key,
            secret_key=secret_key,
            payload=body,
            now=datetime.now(UTC),
            extra_headers=extra_headers,
        )
        if self._proxy_url is not None:
            return await self._send_via_proxy(method, str(target), hdrs, body, limit)
        return await self.send_signed(method, str(target), address, hdrs, body, limit)

    async def send_signed(
        self,
        method: str,
        url: str,
        address: str,
        headers: dict[str, str],
        body: bytes,
        limit: int,
    ) -> tuple[httpx.Response, bytes]:
        """One signed request to the checked address; the egress proxy calls this too."""
        target = httpx.URL(url)
        async with httpx.AsyncClient(
            verify=self._verify, trust_env=False, follow_redirects=False, timeout=self._timeout
        ) as client:
            async with asyncio.timeout(self._timeout):
                request = client.build_request(
                    method,
                    target.copy_with(host=address),
                    headers=headers,
                    content=body if body else None,
                    extensions={"sni_hostname": target.host},
                )
                resp = await client.send(request, stream=True)
                try:  # read at most `limit` bytes: the server is not trusted to be small
                    content = bytearray()
                    async for chunk in resp.aiter_bytes():
                        content += chunk[: limit - len(content)]
                        if len(content) >= limit:
                            break
                finally:
                    await resp.aclose()
        return resp, bytes(content)

    async def _send_via_proxy(
        self, method: str, url: str, headers: dict[str, str], body: bytes, limit: int
    ) -> tuple[httpx.Response, bytes]:
        payload = {
            "method": method,
            "url": url,
            "headers": headers,
            "body_b64": base64.b64encode(body).decode(),
            "limit": limit,
        }
        wait = self._timeout + 2.0  # the proxy's own timeout answers first
        async with httpx.AsyncClient(
            verify=self._egress_ssl or self._verify, trust_env=False, timeout=wait
        ) as client:
            async with asyncio.timeout(wait):
                resp = await client.post(f"{self._proxy_url}/object", json=payload)
        if resp.status_code != 200:
            raise ProxyRefusedError(ErrorClass.CONNECT)
        data = resp.json()
        if data["error"]:
            raise ProxyRefusedError(ErrorClass(data["error"]))
        sent = httpx.Response(data["status_code"], headers=[(k, v) for k, v in data["headers"]])
        return sent, base64.b64decode(data["body_b64"])

    async def put_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
        body: bytes,
        metadata: dict[str, str],
    ) -> Outcome:
        extra = {f"x-amz-meta-{k.lower()}": v for k, v in metadata.items()}
        extra["content-type"] = "application/json"
        began = time.monotonic()
        try:
            resp, content = await self._send(
                "PUT",
                endpoint_url,
                address,
                bucket=bucket,
                region=region,
                access_key=access_key,
                secret_key=secret_key,
                key=key,
                body=body,
                extra_headers=extra,
            )
        except (httpx.HTTPError, TimeoutError, OSError) as err:
            return Outcome(_ms(began), failure_class(err))
        err_cls: ErrorClass | None = None
        if not (200 <= resp.status_code < 300):
            err_cls = ErrorClass.REDIRECT if 300 <= resp.status_code < 400 else ErrorClass.HTTP
        return Outcome(
            _ms(began),
            err_cls,
            resp.status_code,
            tuple(resp.headers.get_list("retry-after")),
            resp.headers.get("date"),
            redact(content) if content else None,
            redact_headers(resp.headers.multi_items()),
        )

    async def head_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> int | None:
        resp, _ = await self._send(
            "HEAD",
            endpoint_url,
            address,
            bucket=bucket,
            region=region,
            access_key=access_key,
            secret_key=secret_key,
            key=key,
        )
        if resp.status_code != 200:
            return None
        return int(resp.headers.get("content-length", "0"))

    async def get_object(
        self,
        endpoint_url: str,
        address: str,
        *,
        bucket: str,
        region: str,
        access_key: str,
        secret_key: str,
        key: str,
    ) -> bytes | None:
        resp, content = await self._send(
            "GET",
            endpoint_url,
            address,
            bucket=bucket,
            region=region,
            access_key=access_key,
            secret_key=secret_key,
            key=key,
            limit=MAX_ARCHIVE_BYTES,
        )
        return content if resp.status_code == 200 else None


def _ms(began: float) -> int:
    return round((time.monotonic() - began) * 1000)
