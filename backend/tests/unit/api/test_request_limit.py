"""WEBHOOK_MAX_IN_FLIGHT_REQUESTS: above the limit a request is refused at once with 503, and every
request gives its slot back however it ends."""

import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from webhooks.api import errors, middleware

LIMIT = 2


class Held:
    """The requests now waiting inside the /hold route, until `release` is set."""

    def __init__(self) -> None:
        self.release = asyncio.Event()
        self.entered: asyncio.Queue[None] = asyncio.Queue()
        self.total = 0

    async def wait_for(self, count: int) -> None:
        async with asyncio.timeout(5):
            for _ in range(count):
                await self.entered.get()


@pytest.fixture
async def held() -> Held:
    return Held()


@pytest.fixture
async def app(held: Held) -> FastAPI:
    app = FastAPI()
    middleware.install(app)
    errors.install(app)
    app.state.request_slots = asyncio.Semaphore(LIMIT)

    @app.get("/hold")
    async def hold() -> None:
        held.total += 1
        held.entered.put_nowait(None)
        await held.release.wait()

    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("boom")

    @app.get("/healthz")
    @app.get("/readyz")
    @app.get("/quick")
    async def quick() -> None:
        return None

    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def _fill(client: httpx.AsyncClient, held: Held) -> list[asyncio.Task[httpx.Response]]:
    tasks = [asyncio.create_task(client.get("/hold")) for _ in range(LIMIT)]
    await held.wait_for(LIMIT)
    return tasks


async def test_a_request_above_the_limit_is_refused_at_once(
    client: httpx.AsyncClient, held: Held
) -> None:
    waiting = await _fill(client, held)
    async with asyncio.timeout(5):  # refused, not queued: nothing has been released
        refused = await client.get("/hold")
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "unavailable"
    assert refused.json()["error"]["request_id"] == refused.headers["X-Request-Id"]
    assert held.total == LIMIT  # it never reached the route
    held.release.set()
    assert [r.status_code for r in await asyncio.gather(*waiting)] == [200] * LIMIT


async def test_finished_requests_give_their_slots_back(
    client: httpx.AsyncClient, held: Held
) -> None:
    waiting = await _fill(client, held)
    assert (await client.get("/quick")).status_code == 503
    held.release.set()
    await asyncio.gather(*waiting)
    held.release.clear()
    again = await _fill(client, held)  # the whole limit is free: the refusal took no slot
    assert (await client.get("/quick")).status_code == 503  # and no slot was given back twice
    held.release.set()
    assert [r.status_code for r in await asyncio.gather(*again)] == [200] * LIMIT


async def test_a_crash_gives_its_slot_back(client: httpx.AsyncClient) -> None:
    crashes = [(await client.get("/crash")).status_code for _ in range(LIMIT + 1)]
    assert crashes == [500] * (LIMIT + 1)
    assert (await client.get("/quick")).status_code == 200


async def test_a_cancelled_request_gives_its_slot_back(
    client: httpx.AsyncClient, held: Held
) -> None:
    waiting = await _fill(client, held)
    waiting[0].cancel()
    await asyncio.gather(waiting[0], return_exceptions=True)
    assert (await client.get("/quick")).status_code == 200
    held.release.set()
    assert (await waiting[1]).status_code == 200


@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
async def test_health_checks_are_answered_at_the_limit(
    client: httpx.AsyncClient, held: Held, path: str
) -> None:
    waiting = await _fill(client, held)
    assert (await client.get(path)).status_code == 200
    held.release.set()
    await asyncio.gather(*waiting)


async def test_without_slots_there_is_no_limit(
    app: FastAPI, client: httpx.AsyncClient, held: Held
) -> None:
    del app.state.request_slots  # as in the management API
    waiting = await _fill(client, held)
    assert (await client.get("/quick")).status_code == 200
    held.release.set()
    await asyncio.gather(*waiting)
