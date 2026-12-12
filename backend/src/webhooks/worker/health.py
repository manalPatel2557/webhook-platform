"""The worker's `/healthz` and `/readyz` (FR-OPS-03, route 33), on a bare asyncio server.

The worker serves no other HTTP, so a framework would be all weight: this answers one GET
per connection and closes it. Readiness covers PostgreSQL and the key provider.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable

from webhooks.services.health import HealthService

Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]


def handler(health: HealthService) -> Handler:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            path = line.split(b" ")[1] if line.count(b" ") >= 2 else b""
            body: dict[str, object]
            if path == b"/healthz":
                status, body = 200, {"status": "ok"}
            elif path == b"/readyz":
                failing = await health.failing()
                status = 503 if failing else 200
                body = {"status": "unavailable" if failing else "ok", "failing": failing}
            else:
                status, body = 404, {"status": "not_found"}
            data = json.dumps(body).encode()
            reason = {200: "OK", 404: "Not Found", 503: "Service Unavailable"}[status]
            writer.write(
                f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode()
                + data
            )
            await writer.drain()
        except (TimeoutError, ConnectionError):
            pass  # a client that sends nothing or goes away gets nothing
        finally:
            writer.close()

    return handle


async def serve(health: HealthService, port: int) -> asyncio.Server:
    return await asyncio.start_server(handler(health), "0.0.0.0", port)  # noqa: S104 (container)
