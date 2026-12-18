"""Dedicated outbound egress proxy service (NFR-SEC-07, NFR-SEC-08).

Workers on an isolated internal network (`internal: true`) have no route to the internet and
forward outbound deliveries here over mutual TLS. The proxy independently runs `SsrfGuard`
before sending through `PinnedTransport` and never follows 3xx redirects. It also looks names up
for them (`EgressResolver`), because public DNS is unreachable from that network too, and sends
the S3 requests they signed (`/object`).
"""

import base64
import os
import ssl
from typing import Any, Literal

import httpx
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel, Field

from webhooks.core.errors import HttpsRequiredError, UrlNotAllowedError
from webhooks.domain.delivery import Outcome
from webhooks.domain.retry_classes import ErrorClass
from webhooks.security.http_transport import PinnedTransport, serialize_outcome
from webhooks.security.s3_client import MAX_ARCHIVE_BYTES, HttpxObjectStorage, failure_class
from webhooks.security.ssrf import Resolver, SsrfGuard, system_resolver


class ForwardRequest(BaseModel):
    url: str
    headers: dict[str, str]
    body_b64: str
    capture: bool = False


class ObjectRequest(BaseModel):
    method: Literal["PUT", "GET", "HEAD"]
    url: str
    headers: dict[str, str]
    body_b64: str = ""
    limit: int = Field(ge=0, le=MAX_ARCHIVE_BYTES)


class ResolveRequest(BaseModel):
    host: str
    port: int


def create_egress_app(
    *,
    allow_http: bool = False,
    resolve: Resolver = system_resolver,
    transport: PinnedTransport | None = None,
    storage: HttpxObjectStorage | None = None,
) -> FastAPI:
    guard = SsrfGuard(allow_http=allow_http, resolve=resolve)
    sender = transport or PinnedTransport()
    objects = storage or HttpxObjectStorage()
    app = FastAPI(title="Webhook Egress Proxy", docs_url=None, redoc_url=None)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/resolve")
    async def lookup(req: ResolveRequest) -> dict[str, list[str]]:
        try:
            return {"addresses": await resolve(req.host, req.port)}
        except (OSError, UnicodeError):
            return {"addresses": []}

    @app.post("/forward")
    async def forward(req: ForwardRequest) -> dict[str, Any]:
        try:
            addresses = await guard.check(req.url)
        except (UrlNotAllowedError, HttpsRequiredError) as refused:
            return serialize_outcome(Outcome(None, _refusal(refused)))
        body = base64.b64decode(req.body_b64)
        outcome = await sender.post(req.url, addresses[0], req.headers, body, capture=req.capture)
        return serialize_outcome(outcome)

    @app.post("/object")
    async def send_object(req: ObjectRequest) -> dict[str, Any]:
        """One S3 request, already signed: the secret key stays with the caller."""
        try:
            addresses = await guard.check(req.url)
            resp, content = await objects.send_signed(
                req.method,
                req.url,
                addresses[0],
                req.headers,
                base64.b64decode(req.body_b64),
                req.limit,
            )
        except (UrlNotAllowedError, HttpsRequiredError) as refused:
            return {"error": _refusal(refused).value}
        except (httpx.HTTPError, TimeoutError, OSError) as error:
            return {"error": failure_class(error).value}
        return {
            "error": None,
            "status_code": resp.status_code,
            "headers": resp.headers.multi_items(),
            "body_b64": base64.b64encode(content).decode(),
        }

    return app


def _refusal(refused: UrlNotAllowedError | HttpsRequiredError) -> ErrorClass:
    unresolvable = any(d["code"] == "unresolvable" for d in refused.details or [])
    return ErrorClass.DNS if unresolvable else ErrorClass.SSRF_BLOCKED


app = create_egress_app(allow_http=os.environ.get("WEBHOOK_DEV_MODE", "false") == "true")


def main() -> None:
    port = int(os.environ.get("WEBHOOK_EGRESS_PORT", "8444"))
    ca = os.environ.get("WEBHOOK_MTLS_CA", "").strip() or None
    cert = os.environ.get("WEBHOOK_MTLS_CERT", "").strip() or None
    key = os.environ.get("WEBHOOK_MTLS_KEY", "").strip() or None
    host = "0.0.0.0"  # noqa: S104  container port; reachability is limited by mTLS + network policy
    if ca and cert and key:
        uvicorn.run(
            app,
            host=host,
            port=port,
            ssl_certfile=cert,
            ssl_keyfile=key,
            ssl_ca_certs=ca,
            ssl_cert_reqs=ssl.CERT_REQUIRED,
        )
    elif os.environ.get("WEBHOOK_DEV_MODE", "false") == "true":
        uvicorn.run(app, host=host, port=port)
    else:  # fail closed: a plaintext, unauthenticated relay must never run in production
        raise SystemExit("WEBHOOK_MTLS_CA, WEBHOOK_MTLS_CERT and WEBHOOK_MTLS_KEY are required")


if __name__ == "__main__":
    main()
