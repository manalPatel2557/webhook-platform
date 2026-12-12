"""Chaos receiver: a fake customer server that misbehaves on demand (design C.1, T22).

    python receiver.py [port]        # default 9000

The path picks the behaviour:
    /ok                      200
    /status/<code>           that status, for example /status/410 or /status/500
    /slow/<seconds>          waits, then 200 (the platform gives up after 15 s)
    /retry-after/<value>     429 with that Retry-After, for example /retry-after/120
    /redirect                302 to the cloud metadata address, which must not be followed
    /flaky/<percent>         500 that share of the time, otherwise 200
    /echo                    200 with the request's headers and body (tests response capture)
GET /log returns every request received as JSON. With CHAOS_SECRET set to an endpoint's
`whsec_` secret, each entry says whether its signature verified (FR-DEL-01).

Standard library only, so it runs on any Python 3.12 without installing anything.
"""

import base64
import hashlib
import hmac
import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar
from urllib.parse import urlsplit


def signature_valid(headers: Any, body: bytes, secret: str | None) -> bool | None:
    if not secret:
        return None
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    sent = (s.removeprefix("v1,") for s in headers.get("webhook-signature", "").split(" "))
    return any(hmac.compare_digest(expected, s) for s in sent)


class Receiver(BaseHTTPRequestHandler):
    log: ClassVar[list[dict[str, Any]]] = []
    lock = threading.Lock()

    def do_GET(self) -> None:
        if self.path != "/log":
            return self._answer(404)
        with self.lock:
            body = json.dumps(self.log).encode()
        self._answer(200, body=body)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        with self.lock:
            self.log.append(
                {
                    "path": self.path,
                    "webhook_id": self.headers.get("webhook-id"),
                    "webhook_timestamp": self.headers.get("webhook-timestamp"),
                    "host": self.headers.get("host"),
                    "body": body.decode("utf-8", "replace"),
                    "signature_valid": signature_valid(
                        self.headers, body, os.environ.get("CHAOS_SECRET")
                    ),
                }
            )
        mode, _, arg = urlsplit(self.path).path.strip("/").partition("/")
        if mode == "status":
            self._answer(int(arg))
        elif mode == "slow":
            time.sleep(float(arg))
            self._answer(200)
        elif mode == "retry-after":
            self._answer(429, {"Retry-After": arg})
        elif mode == "redirect":
            self._answer(302, {"Location": "http://169.254.169.254/latest/meta-data/"})
        elif mode == "echo":
            self._answer(200, body=bytes(self.headers) + body)
        elif mode == "flaky":
            failed = random.random() * 100 < float(arg)  # noqa: S311 (a test fault, not a secret)
            self._answer(500 if failed else 200)
        else:
            self._answer(200 if mode == "ok" else 404)

    def _answer(
        self, status: int, headers: dict[str, str] | None = None, body: bytes = b""
    ) -> None:
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # the /log endpoint is the record


def serve(port: int = 9000) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("0.0.0.0", port), Receiver)  # noqa: S104 (a test container)
    server.daemon_threads = True
    return server


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 9000).serve_forever()
