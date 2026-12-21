"""Seed the local stack for manual testing, then prove one delivery end to end.

    docker compose -f docker-compose.yml -f docker-compose.manual.yml up -d receiver receiver-tunnel
    python scripts/manual-seed.py [--api http://127.0.0.1:8000] [--receiver-url https://x.trycloudflare.com]

It registers a fresh user and tenant, then creates an event type (order.created), an application,
two endpoints on the receiver (/ok always answers 200, /flaky/50 fails half the time, so retries
show up) and an API key, and sends one message. It waits until the receiver logs a delivery.

The login, API key and IDs go to secrets/manual-test.json (git-ignored), never to the screen.
Standard library only.
"""

import argparse
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.manual.yml"]


def call(api: str, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(api + path, data=data, method=method, headers=headers or {})
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (local stack)
            raw = resp.read()
    except urllib.error.HTTPError as err:
        sys.exit(f"{method} {path} -> {err.code}: {err.read().decode(errors='replace')}")
    return json.loads(raw) if raw else None


def tunnel_url() -> str:
    """The quick tunnel prints its random URL in its log; wait for it."""
    for _ in range(30):
        logs = subprocess.run(
            [*COMPOSE, "logs", "receiver-tunnel"], cwd=ROOT, capture_output=True, text=True
        ).stdout
        found = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", logs)
        if found:
            return found[-1]  # the newest, if the tunnel restarted
        time.sleep(2)
    sys.exit("No tunnel URL in the receiver-tunnel log. Is it running? (see the usage above)")


def create_endpoint(api: str, auth: dict[str, str], app_id: str, url: str, note: str) -> str:
    # The API resolves the new tunnel's name on save (FR-END-02); a fresh one can take a few
    # seconds to appear in DNS, so a refusal is retried for up to a minute.
    body = {"url": url, "filters": ["order.created"], "description": note}
    for _ in range(12):
        req = urllib.request.Request(
            f"{api}/v1/apps/{app_id}/endpoints", data=json.dumps(body).encode(), method="POST",
            headers={**auth, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
                return str(json.loads(resp.read())["id"])
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")
            if err.code != 422:
                sys.exit(f"POST endpoints -> {err.code}: {detail}")
            print(f"  endpoint refused for now ({detail[:120]}); retrying in 5 s")
            time.sleep(5)
    sys.exit("The endpoint URL was refused for a minute; check the tunnel URL resolves.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--receiver-url", help="default: read from the receiver-tunnel log")
    parser.add_argument("--receiver-log", default="http://127.0.0.1:9000/log")
    args = parser.parse_args()
    api = args.api.rstrip("/")

    receiver = (args.receiver_url or tunnel_url()).rstrip("/")
    print(f"receiver: {receiver}")

    email = f"manual-{secrets.token_hex(4)}@example.test"
    password = secrets.token_urlsafe(18)
    reg = call(api, "POST", "/v1/auth/register",
               {"email": email, "password": password, "tenant_name": "Manual test"})
    tenant_id = str(reg["tenant"]["id"])
    auth = {"Authorization": f"Bearer {reg['session_token']}", "X-Tenant-Id": tenant_id}
    print(f"registered a user, tenant {tenant_id}")

    call(api, "POST", "/v1/event-types", {"name": "order.created", "description": "Manual test"}, auth)
    app_id = str(call(api, "POST", "/v1/apps", {"name": "Shop"}, auth)["id"])
    ok_id = create_endpoint(api, auth, app_id, f"{receiver}/ok", "always 200")
    flaky_id = create_endpoint(api, auth, app_id, f"{receiver}/flaky/50", "fails half the time")
    key = call(api, "POST", "/v1/api-keys",
               {"name": "manual", "scopes": ["messages:write", "messages:read"]}, auth)["key"]
    print(f"app {app_id}, endpoints {ok_id} (ok) and {flaky_id} (flaky)")

    before = len(call(args.receiver_log.rsplit("/", 1)[0], "GET", "/log"))
    msg = call(api, "POST", f"/v1/apps/{app_id}/messages",
               {"event_type": "order.created", "data": {"order_id": 1, "total": "9.99"}},
               {"Authorization": f"Bearer {key}", "Idempotency-Key": secrets.token_hex(8)})
    print(f"message {msg['id']} accepted, {msg['endpoints_matched']} endpoints matched")

    out = ROOT / "secrets" / "manual-test.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({
        "dashboard": api, "email": email, "password": password, "tenant_id": tenant_id,
        "app_id": app_id, "endpoint_ok": ok_id, "endpoint_flaky": flaky_id, "api_key": key,
        "receiver_url": receiver, "receiver_log": args.receiver_log,
    }, indent=2))
    print(f"login, API key and IDs saved to {out}")

    for _ in range(30):
        log = call(args.receiver_log.rsplit("/", 1)[0], "GET", "/log")
        if any(e["path"] == "/ok" for e in log[before:]):
            print(f"delivered: the receiver logged {len(log) - before} request(s); see {args.receiver_log}")
            return
        time.sleep(1)
    sys.exit("No delivery reached the receiver in 30 s; check `docker compose logs worker`.")


if __name__ == "__main__":
    main()
