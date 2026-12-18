"""Real-PostgreSQL fixtures (design C.5.9).

The session builds a fresh `webhooks_test` database and migrates it as the plain owner role.
Tests then connect as `webhook_app` and `webhook_worker` themselves, never as the owner, so a
missing grant fails a test rather than production. Without the database URLs the tests are
skipped locally and fail in CI.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config

from webhooks.core.ids import new_id

_BACKEND = Path(__file__).parents[2]
_ROLES = ("BOOTSTRAP", "OWNER", "APP", "WORKER")


def _url(role: str, database: str) -> str:
    url = os.environ[f"WEBHOOK_{role}_DATABASE_URL"]
    return url.rsplit("/", 1)[0] + "/" + database


async def _recreate(admin_url: str) -> None:
    conn = await asyncpg.connect(admin_url.replace("+asyncpg", ""))
    await conn.execute("DROP DATABASE IF EXISTS webhooks_test WITH (FORCE)")
    await conn.execute("CREATE DATABASE webhooks_test OWNER webhook_owner")
    await conn.close()


@pytest.fixture(scope="session")
def database() -> None:
    if not all(os.environ.get(f"WEBHOOK_{r}_DATABASE_URL") for r in _ROLES):
        if os.environ.get("CI"):
            pytest.fail("CI must set WEBHOOK_BOOTSTRAP/OWNER/APP/WORKER_DATABASE_URL")
        pytest.skip("no PostgreSQL configured")
    asyncio.run(_recreate(os.environ["WEBHOOK_BOOTSTRAP_DATABASE_URL"]))
    config = Config(str(_BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND / "migrations"))
    config.set_main_option("sqlalchemy.url", _url("OWNER", "webhooks_test"))
    command.upgrade(config, "head")


async def _connect(role: str) -> asyncpg.Connection:
    return await asyncpg.connect(_url(role, "webhooks_test").replace("+asyncpg", ""))


@pytest.fixture
async def owner(database: None) -> AsyncIterator[asyncpg.Connection]:
    """Seeds and inspects rows across tenants, so it is the bootstrap superuser, which no
    deployed service uses. `plain_owner` is the real webhook_owner."""
    conn = await _connect("BOOTSTRAP")
    yield conn
    await conn.close()


@pytest.fixture
async def plain_owner(database: None) -> AsyncIterator[asyncpg.Connection]:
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


@asynccontextmanager
async def tenant(conn: asyncpg.Connection, tenant_id: str) -> AsyncIterator[None]:
    """One transaction with a tenant context, set the way UnitOfWork.begin() will set it."""
    async with conn.transaction():
        await conn.execute("SELECT set_config('app.tenant_id', $1, true)", tenant_id)
        yield


@dataclass
class Seed:
    tenant: str
    other_tenant: str
    application: str
    endpoint: str
    other_endpoint: str  # belongs to other_tenant
    message: str
    user: str


@pytest.fixture
async def seed(owner: asyncpg.Connection) -> Seed:
    s = Seed(
        new_id("ten"),
        new_id("ten"),
        new_id("app"),
        new_id("ep"),
        new_id("ep"),
        new_id("msg"),
        new_id("usr"),
    )
    other_app = new_id("app")
    await owner.execute(
        "INSERT INTO tenants (id, name) VALUES ($1, 'A'), ($2, 'B')", s.tenant, s.other_tenant
    )
    await owner.execute(
        "INSERT INTO applications (tenant_id, id, name) VALUES ($1, $2, 'a'), ($3, $4, 'b')",
        s.tenant,
        s.application,
        s.other_tenant,
        other_app,
    )
    await owner.execute(
        "INSERT INTO endpoints (tenant_id, id, application_id, url) VALUES"
        " ($1, $2, $3, 'https://a.example'), ($4, $5, $6, 'https://b.example')",
        s.tenant,
        s.endpoint,
        s.application,
        s.other_tenant,
        s.other_endpoint,
        other_app,
    )
    await owner.execute(
        "INSERT INTO messages (tenant_id, id, application_id, event_type, body,"
        " body_size) VALUES ($1, $2, $3, 'a.b', '\\x7b7d', 2)",
        s.tenant,
        s.message,
        s.application,
    )
    await owner.execute(
        "INSERT INTO users (id, email, password_hash) VALUES ($1, $2, 'x')",
        s.user,
        f"{s.user.lower()}@example.com",
    )
    return s
