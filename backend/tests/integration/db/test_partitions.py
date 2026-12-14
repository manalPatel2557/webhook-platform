"""maintain-partitions on real PostgreSQL (C.5.9, DB-08, DB-19, DR-08)."""

from datetime import date, timedelta

import asyncpg
import pytest
from asyncpg.exceptions import InsufficientPrivilegeError
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.cli import admin
from webhooks.core.ids import new_id
from webhooks.db.repositories.partitions import maintain_attempt_partitions

from ..conftest import Seed, _url

_BASE = date(2099, 1, 1)  # far from today, so tests that use now() are unaffected


def _name(day: date) -> str:
    return "delivery_attempts_" + day.strftime("%Y%m%d")


def _days(start: date, count: int) -> list[str]:
    return [_name(start + timedelta(days=n)) for n in range(count)]


async def _run(today: date, retention_days: int = 30) -> list[tuple[str, str]]:
    engine = create_async_engine(_url("OWNER", "webhooks_test"))
    try:
        async with engine.begin() as conn:
            return await maintain_attempt_partitions(conn, today, 7, retention_days)
    finally:
        await engine.dispose()


async def _partitions(owner: asyncpg.Connection, prefix: str) -> list[str]:
    rows = await owner.fetch(
        "SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid"
        " WHERE i.inhparent = 'delivery_attempts'::regclass AND c.relname LIKE $1"
        " ORDER BY c.relname",
        prefix + "%",
    )
    return [r["relname"] for r in rows]


async def test_creates_ahead_is_idempotent_and_drops_after_retention(
    owner: asyncpg.Connection, seed: Seed
) -> None:
    # partitions other tests made for the real today are past retention here, so they drop
    first = [c for c in await _run(_BASE) if c[1].startswith("delivery_attempts_2099")]
    assert first == [("created", n) for n in _days(_BASE, 8)]  # today + 7 ahead
    assert await _run(_BASE) == []  # the second run changes nothing

    job, attempt = new_id("job"), new_id("att")
    await owner.execute(
        "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)"
        " VALUES ($1, $2, $3, $4, 'pending')",
        seed.tenant,
        job,
        seed.message,
        seed.endpoint,
    )
    await owner.execute(
        "INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number,"
        " fencing_token, worker_id, started_at)"
        " VALUES ($1, $2, $3, $4, 1, 1, 'w1', '2099-01-01 23:59:59+00')",
        seed.tenant,
        attempt,
        job,
        seed.endpoint,
    )

    # 37 days on, the cutoff is 2099-01-08: days 1-7 have ended before it, day 8 has not
    later = _BASE + timedelta(days=37)
    changes = await _run(later)
    assert [n for a, n in changes if a == "created"] == _days(later, 8)
    dropped = [n for a, n in changes if a == "dropped" and n.startswith("delivery_attempts_2099")]
    assert dropped == _days(_BASE, 7)
    assert await _partitions(owner, "delivery_attempts_209901") == [_name(_BASE + timedelta(7))]
    assert (
        await owner.fetchval("SELECT count(*) FROM delivery_attempts WHERE id = $1", attempt) == 0
    )


@pytest.mark.parametrize("retention_days", [0, 91])
async def test_retention_outside_1_to_90_days_is_refused(
    database: None, retention_days: int
) -> None:
    with pytest.raises(DBAPIError, match="retention_days must be 1-90"):
        await _run(date(2098, 1, 1), retention_days)


async def test_app_roles_cannot_run_maintenance_or_drop_partitions(
    app: asyncpg.Connection, worker: asyncpg.Connection
) -> None:
    await _run(date(2098, 6, 1))
    for conn in (app, worker):
        with pytest.raises(InsufficientPrivilegeError):
            await conn.fetch("SELECT * FROM maintain_attempt_partitions('2098-06-01', 7, 30)")
        with pytest.raises(InsufficientPrivilegeError):
            await conn.execute("DROP TABLE delivery_attempts_20980601")


def test_cli_creates_the_partitions_for_today(
    database: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("WEBHOOK_OWNER_DATABASE_URL", _url("OWNER", "webhooks_test"))
    admin.main(["maintain-partitions"])
    admin.main(["maintain-partitions"])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 8
    assert all(line.startswith("created delivery_attempts_") for line in lines)
