"""WEBHOOK_MAX_IN_FLIGHT_REQUESTS on the real app and database: overload is refused, not queued.

tests/unit/api/test_request_limit.py checks the middleware alone; here the limit comes from the
setting and is reached by real message requests, held open where they enter the service.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from webhooks.api.main import create_app

from .conftest import PASSWORD, bearer, fake_resolve, new_email

LIMIT = 2


class Gate:
    """Holds IngestionService.send until `release` is set, then lets it run or raises `error`."""

    def __init__(self, send: Callable[..., Awaitable[Any]]) -> None:
        self._send = send
        self.release = asyncio.Event()
        self.error: Exception | None = None
        self._entered: asyncio.Queue[None] = asyncio.Queue()

    async def send(self, *args: Any, **kwargs: Any) -> Any:
        self._entered.put_nowait(None)
        await self.release.wait()
        if self.error is not None:
            raise self.error
        return await self._send(*args, **kwargs)

    async def reached(self, count: int) -> None:
        async with asyncio.timeout(10):
            for _ in range(count):
                await self._entered.get()


@pytest.fixture
async def app(api_env: None, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("WEBHOOK_MAX_IN_FLIGHT_REQUESTS", str(LIMIT))
    app = create_app(resolve=fake_resolve)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def http(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def send(http: httpx.AsyncClient) -> Callable[[], Awaitable[httpx.Response]]:
    """Sends one message as the owner of a new tenant."""
    account = {"email": new_email(), "password": PASSWORD, "tenant_name": "Acme"}
    body = (await http.post("/v1/auth/register", json=account)).json()
    owner = bearer(body["session_token"], body["tenant"]["id"])
    app_id = (await http.post("/v1/apps", json={"name": "Load"}, headers=owner)).json()["id"]
    created = await http.post("/v1/event-types", json={"name": "load.sent"}, headers=owner)
    assert created.status_code == 201, created.text

    async def one() -> httpx.Response:
        message = {"event_type": "load.sent", "data": {}}
        return await http.post(f"/v1/apps/{app_id}/messages", json=message, headers=owner)

    return one


@pytest.fixture
def gate(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> Gate:
    gate = Gate(app.state.ingestion.send)
    monkeypatch.setattr(app.state.ingestion, "send", gate.send)
    return gate


async def _fill(
    send: Callable[[], Awaitable[httpx.Response]], gate: Gate
) -> list[asyncio.Future[httpx.Response]]:
    held = [asyncio.ensure_future(send()) for _ in range(LIMIT)]
    await gate.reached(LIMIT)
    return held


async def test_above_the_limit_requests_get_503_and_health_checks_still_answer(
    http: httpx.AsyncClient, send: Callable[[], Awaitable[httpx.Response]], gate: Gate
) -> None:
    held = await _fill(send, gate)
    async with asyncio.timeout(10):  # nothing is released: a queued request would hang here
        for refused in [await send(), await http.get("/v1/apps")]:
            assert refused.status_code == 503
            error = refused.json()["error"]
            assert set(error) == {"code", "message", "request_id"}
            assert error["code"] == "unavailable"
            assert error["request_id"] == refused.headers["X-Request-Id"]
        assert (await http.get("/healthz")).json() == {"status": "ok"}
        ready = await http.get("/readyz")
    assert (ready.status_code, ready.json()) == (200, {"status": "ok", "failing": []})
    gate.release.set()
    assert [r.status_code for r in await asyncio.gather(*held)] == [202] * LIMIT


@pytest.mark.parametrize("ending", ["success", "exception", "client cancellation"])
async def test_every_ending_gives_exactly_its_slot_back(
    send: Callable[[], Awaitable[httpx.Response]], gate: Gate, ending: str
) -> None:
    held = await _fill(send, gate)
    if ending == "client cancellation":
        for request in held:
            request.cancel()
        ended = await asyncio.gather(*held, return_exceptions=True)
        assert all(isinstance(e, asyncio.CancelledError) for e in ended)
    else:
        gate.error = RuntimeError("boom") if ending == "exception" else None
        gate.release.set()
        expected = 500 if ending == "exception" else 202
        assert [r.status_code for r in await asyncio.gather(*held)] == [expected] * LIMIT
    gate.release.clear()
    gate.error = None

    again = await _fill(send, gate)  # all slots are free again
    assert (await send()).status_code == 503  # and there are no more than before
    gate.release.set()
    assert [r.status_code for r in await asyncio.gather(*again)] == [202] * LIMIT


@pytest.mark.parametrize("value", ["0", "-1"])
async def test_a_limit_below_one_stops_the_start(
    api_env: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("WEBHOOK_MAX_IN_FLIGHT_REQUESTS", value)
    app = create_app(resolve=fake_resolve)
    with pytest.raises(SystemExit, match="WEBHOOK_MAX_IN_FLIGHT_REQUESTS must be a whole number"):
        async with app.router.lifespan_context(app):
            pass
