"""Probes of the split stack, run by scripts/split-smoke.sh inside a `worker` container: same
network, certificate and database role as the real worker. Standard library and worker packages."""

import asyncio
import json
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import asyncpg
from redis import Redis
from redis.exceptions import RedisError

CA, CERT, KEY = "/certs/ca.crt", "/certs/tls.crt", "/certs/tls.key"
FRONT = "http://caddy:8080"
DB = os.environ["WEBHOOK_WORKER_DATABASE_URL"].replace("+asyncpg", "")
failed = 0


def check(name: str, ok: bool, detail: object = "") -> None:
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", name if detail == "" else f"{name}: {detail}", flush=True)


def call(method: str, path: str, body: object = None, headers: dict[str, str] | None = None) -> Any:
    """(status, JSON body) through the front proxy."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(  # noqa: S310
        FRONT + path, data, {"content-type": "application/json", **(headers or {})}, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except OSError as error:
        return 0, str(error)
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw[:80]


def until(get: Any, seconds: float = 60) -> Any:
    end = time.monotonic() + seconds
    while not (value := get()) and time.monotonic() < end:
        time.sleep(0.5)
    return value


def tls(cert: bool) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=CA)
    if cert:
        context.load_cert_chain(CERT, KEY)
    return context


def get_direct(url: str, context: ssl.SSLContext | None) -> str:
    try:
        with urllib.request.urlopen(url, timeout=5, context=context) as response:  # noqa: S310
            return str(response.status)
    except urllib.error.HTTPError as error:
        return str(error.code)
    except (OSError, ValueError) as error:  # http.client errors are either
        return f"refused ({type(error).__name__})"
    except Exception as error:  # BadStatusLine and the like: not an HTTP answer
        return f"refused ({type(error).__name__})"


def refusals() -> None:
    for service, port, path in (
        ("ingestion-api", 8000, "/healthz"),
        ("management-api", 8000, "/healthz"),
        ("egress-proxy", 8444, "/healthz"),
        ("dashboard", 3443, "/login"),
    ):
        host = f"{service}:{port}{path}"
        with_cert = get_direct(f"https://{host}", tls(cert=True))
        check(f"{service} answers a client with a certificate", with_cert == "200", with_cert)
        for kind, url, context in (
            ("a client without a certificate", f"https://{host}", tls(cert=False)),
            ("plain HTTP", f"http://{host}", None),
        ):
            got = get_direct(url, context)
            check(f"{service} refuses {kind}", got == "400" or got.startswith("refused"), got)
    check("dashboard's plain port is closed", get_direct("http://dashboard:3000/login", None)
          .startswith("refused"))  # fmt: skip

    good = Redis(host="valkey", port=6379, ssl=True, ssl_ca_certs=CA, ssl_certfile=CERT,
                 ssl_keyfile=KEY)  # fmt: skip
    check("rate-limit counters reach valkey over mTLS", bool(good.keys("rl:*")))
    for kind, kwargs in (("plain", {}), ("certificate-less", {"ssl": True, "ssl_ca_certs": CA})):
        try:
            Redis(host="valkey", port=6379, socket_timeout=5, **kwargs).ping()  # type: ignore[arg-type]
            check(f"valkey refuses {kind} clients", False)
        except (RedisError, OSError) as error:
            check(f"valkey refuses {kind} clients", True, type(error).__name__)


async def database() -> None:
    conn = await asyncpg.connect(DB, ssl=tls(cert=True))
    sessions = await conn.fetchrow("SELECT ssl, version, client_dn FROM pg_stat_ssl"
                                   " WHERE pid = pg_backend_pid()")  # fmt: skip
    check("postgres accepts the worker over mTLS", sessions["ssl"], tuple(sessions))
    await conn.close()
    bootstrap = DB.replace("webhook_worker:", "webhook_bootstrap:")
    for kind, dsn, context in (
        ("plain connections", DB, False),
        ("clients without a certificate", DB, tls(cert=False)),
        ("the bootstrap superuser", bootstrap, tls(cert=True)),
    ):
        try:
            await (await asyncpg.connect(dsn, ssl=context, timeout=5)).close()
            check(f"postgres refuses {kind}", False)
        except (asyncpg.PostgresError, OSError) as error:
            refused = isinstance(error, asyncpg.InvalidAuthorizationSpecificationError)
            check(f"postgres refuses {kind}", refused, str(error)[:90])


def no_direct_egress() -> None:
    for host, port in (("203.0.114.10", 9000), ("1.1.1.1", 443)):
        try:
            socket.create_connection((host, port), timeout=3).close()
            check(f"worker cannot reach {host} itself", False)
        except OSError as error:
            check(f"worker cannot reach {host} itself", True, type(error).__name__)


def deliver() -> dict[str, str]:
    ready = until(lambda: call("GET", "/readyz")[0] == 200, 90)
    check("/readyz through the front proxy", ready)
    # /readyz is management-api's answer: the other two start on their own, and until they listen
    # caddy answers 502. Without a credential ingestion-api answers 401.
    dashboard = until(lambda: call("GET", "/login")[0] == 200)
    check("dashboard page through both mTLS hops", dashboard)
    up = until(lambda: call("POST", "/v1/apps/x/messages", {})[0] == 401)
    check("ingestion refuses a message without a credential", up)
    new = {"email": f"{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex,
           "tenant_name": "Smoke"}  # fmt: skip
    status, _ = call("POST", "/api/session", {"mode": "register", **new}, {"x-dashboard": "1"})
    check("dashboard reaches the management API (register)", status == 200, status)
    status, me = call("POST", "/v1/auth/login", {k: new[k] for k in ("email", "password")})
    check("sign in through the front proxy", status == 200, status)
    auth = {"authorization": f"Bearer {me['session_token']}",
            "x-tenant-id": me["memberships"][0]["tenant_id"]}  # fmt: skip
    app = call("POST", "/v1/apps", {"name": "Smoke"}, auth)[1]["id"]
    call("POST", "/v1/event-types", {"name": "smoke.ping"}, auth)

    def save(url: str) -> Any:
        return call("POST", f"/v1/apps/{app}/endpoints", {"url": url, "filters": ["*"]}, auth)

    for kind, url, reason in (
        ("an internal", "http://postgres:5432/", "private_address"),
        ("an unknown", "http://no-such-host.invalid/", "unresolvable"),
    ):
        status, body = save(url)
        codes = (body["error"]["code"], body["error"]["details"][0]["code"])
        check(f"{kind} host name is refused", codes == ("url_not_allowed", reason), codes)
    status, body = save("http://receiver:9000/hook")
    check("an endpoint with a host name is saved", status == 201, status if status == 201 else body)
    message = {"event_type": "smoke.ping", "data": {"n": 1}}
    status, sent = call("POST", f"/v1/apps/{app}/messages", message, auth)
    check("ingestion accepts a message", status == 202, status)

    def attempts() -> Any:
        return call("GET", f"/v1/apps/{app}/messages/{sent['id']}/attempts", None, auth)[1]["data"]

    first = until(attempts, 60) or [{}]
    check("delivered through the egress proxy", first[0].get("status_code") == 200, first[0])
    return {"app": app, **auth}


def isolation(app: str, auth: dict[str, str]) -> None:
    """management-api is stopped: ingestion goes on (NFR-SCAL-03)."""
    check("management API is down", call("GET", "/v1/apps", None, auth)[0] in (0, 502, 503, 504))
    message = {"event_type": "smoke.ping", "data": {"n": 2}}
    status, _ = call("POST", f"/v1/apps/{app}/messages", message, auth)
    check("ingestion works without it", status == 202, status)


if sys.argv[1:] == ["isolation"]:
    state = json.loads(os.environ["PROBE_STATE"])
    isolation(state.pop("app"), state)
else:
    saved = deliver()
    refusals()
    asyncio.run(database())
    no_direct_egress()
    # caddy answers and closes while the client may still be sending, so now and then (2 of 70) the
    # client sees a reset instead of the answer; the body is refused either way
    big = [call("POST", "/v1/apps/x/messages", "a" * 270_400) for _ in range(10)]
    answers = [a for a in big if a[0] != 0]
    ok = bool(answers) and all(
        a[0] == 413 and a[1]["error"]["code"] == "payload_too_large" for a in answers
    ) and all("reset" in a[1] for a in big if a[0] == 0)  # fmt: skip
    check("ten bodies above the limit: JSON 413 or a closed connection", ok,
          [a[0] for a in big])  # fmt: skip
    files = sorted(p.name for p in Path("/certs").iterdir())
    check("the worker sees only its own certificate", files == ["ca.crt", "tls.crt", "tls.key"])
    print("STATE " + json.dumps(saved))  # a throwaway tenant's session, for the isolation step
sys.exit(1 if failed else 0)
