"""Real-PostgreSQL fixtures (design C.5.9).

The session builds a fresh `webhooks_test` database and migrates it as the owner. Tests then
connect as `webhook_app` and `webhook_worker` themselves, never as the owner, so a missing
grant fails a test rather than production. Without the database URLs the tests are skipped
locally and fail in CI.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config

_BACKEND = Path(__file__).parents[3]
_ROLES = ("OWNER", "APP", "WORKER")


def _url(role: str, database: str) -> str:
    url = os.environ[f"WEBHOOK_{role}_DATABASE_URL"]
    return url.rsplit("/", 1)[0] + "/" + database


async def _recreate(admin_url: str) -> None:
    conn = await asyncpg.connect(admin_url.replace("+asyncpg", ""))
    await conn.execute("DROP DATABASE IF EXISTS webhooks_test WITH (FORCE)")
    await conn.execute("CREATE DATABASE webhooks_test")
    await conn.close()


@pytest.fixture(scope="session")
def database() -> None:
    if not all(os.environ.get(f"WEBHOOK_{r}_DATABASE_URL") for r in _ROLES):
        if os.environ.get("CI"):
            pytest.fail("CI must set WEBHOOK_OWNER/APP/WORKER_DATABASE_URL")
        pytest.skip("no PostgreSQL configured")
    asyncio.run(_recreate(os.environ["WEBHOOK_OWNER_DATABASE_URL"]))
    config = Config(str(_BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND / "migrations"))
    config.set_main_option("sqlalchemy.url", _url("OWNER", "webhooks_test"))
    command.upgrade(config, "head")


async def _connect(role: str) -> asyncpg.Connection:
    return await asyncpg.connect(_url(role, "webhooks_test").replace("+asyncpg", ""))


@pytest.fixture
async def owner(database: None) -> AsyncIterator[asyncpg.Connection]:
    conn = await _connect("OWNER")
    yield conn
    await conn.close()


@pytest.fixture
async def app(database: None) -> AsyncIterator[asyncpg.Connection]:
    conn = await _connect("APP")
    yield conn
    await conn.close()


@pytest.fixture
async def worker(database: None) -> AsyncIterator[asyncpg.Connection]:
    conn = await _connect("WORKER")
    yield conn
    await conn.close()
