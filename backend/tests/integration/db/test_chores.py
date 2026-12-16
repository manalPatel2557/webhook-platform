"""The worker's chores on real PostgreSQL as webhook_worker: bulk replay pages (FR-LOG-04) and
failure notices grouped per endpoint, emailed to owners and admins (FR-END-06)."""

from collections.abc import Sequence

import asyncpg

from webhooks.core.ids import new_id
from webhooks.db.session import SqlUnitOfWork
from webhooks.services.chores import ChoreService

from .conftest import Shop, _endpoint, _http, _worker


class FakeMailer:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[list[str], str, str]] = []
        self.fail = fail

    async def send(self, to: Sequence[str], subject: str, body: str) -> None:
        if self.fail:
            raise OSError("smtp down")
        self.sent.append((list(to), subject, body))


async def _owner_user(owner: asyncpg.Connection, shop: Shop, role: str = "owner") -> str:
    user, email = new_id("usr"), new_id("usr").lower() + "@example.com"
    await owner.execute(
        "INSERT INTO users (id, email, password_hash) VALUES ($1, $2, 'x')", user, email
    )
    await owner.execute(
        "INSERT INTO memberships (tenant_id, user_id, role) VALUES ($1, $2, $3)",
        shop.tenant,
        user,
        role,
    )
    return email


async def test_bulk_replay_resends_the_newest_failed_job_of_each_message(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    endpoint = await _endpoint(owner, shop, 3)
    jobs = [
        r["id"]
        for r in await owner.fetch(
            "SELECT id FROM delivery_jobs WHERE endpoint_id = $1 ORDER BY id", endpoint
        )
    ]
    # all three jobs are for the same message: only the newest counts, and it is dead
    await owner.execute(
        "UPDATE delivery_jobs SET status = 'dead', finished_at = now(),"
        " created_at = now() - interval '1 hour' WHERE endpoint_id = $1",
        endpoint,
    )
    await owner.execute(
        "UPDATE delivery_jobs SET created_at = now() - interval '30 minutes' WHERE id = $1",
        jobs[-1],
    )
    task = new_id("rpl")
    await owner.execute(
        "INSERT INTO replay_tasks (tenant_id, id, endpoint_id, since, statuses)"
        " VALUES ($1, $2, $3, now() - interval '1 day', ARRAY['dead','cancelled'])",
        shop.tenant,
        task,
        endpoint,
    )
    await ChoreService(uow, None).run_once()
    row = await owner.fetchrow("SELECT status, replayed FROM replay_tasks WHERE id = $1", task)
    assert tuple(row) == ("done", 1)
    [replay] = await owner.fetch(
        "SELECT replay_of_job_id, status, message_id FROM delivery_jobs"
        " WHERE endpoint_id = $1 AND replay_of_job_id IS NOT NULL",
        endpoint,
    )
    assert (replay["replay_of_job_id"], replay["status"]) == (jobs[-1], "pending")
    await ChoreService(uow, None).run_once()  # done: nothing more
    assert (
        await owner.fetchval("SELECT count(*) FROM delivery_jobs WHERE endpoint_id = $1", endpoint)
        == 4
    )


async def test_410_notice_is_emailed_once_and_later_events_wait_an_hour(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    email = await _owner_user(owner, shop)
    await _owner_user(owner, shop, "viewer")  # viewers are not emailed
    endpoint = await _endpoint(owner, shop, 1)
    w = _worker(uow)
    [lease] = await w.claim(shop.tenant)
    started = await w.start(lease)
    assert started is not None
    assert await w.record(lease, started, _http(410))

    mailer = FakeMailer()
    await ChoreService(uow, mailer).run_once()
    [(to, subject, body)] = mailer.sent
    assert to == [email]
    assert endpoint in subject
    assert "410" in body
    assert "https://" not in body  # host only, never the URL (FR-OPS-07)

    async with uow.begin(tenant_id=shop.tenant) as repos:  # a later event of the endpoint
        await repos.notices.fold(endpoint, dead=2)
    await ChoreService(uow, mailer).run_once()
    assert len(mailer.sent) == 1  # grouped: at most one email an hour
    wait = await owner.fetchval(
        "SELECT next_attempt_at - now() FROM notices WHERE endpoint_id = $1 AND sent_at IS NULL",
        endpoint,
    )
    assert wait.total_seconds() > 3500


async def test_a_failed_email_is_retried_with_backoff(
    uow: SqlUnitOfWork, owner: asyncpg.Connection, shop: Shop
) -> None:
    await _owner_user(owner, shop)
    endpoint = await _endpoint(owner, shop, 1)
    async with uow.begin(tenant_id=shop.tenant) as repos:
        await repos.notices.fold(endpoint, dead=1)
    await ChoreService(uow, FakeMailer(fail=True)).run_once()
    row = await owner.fetchrow(
        "SELECT attempts, sent_at, failed_at, next_attempt_at > now() AS later FROM notices"
        " WHERE endpoint_id = $1",
        endpoint,
    )
    assert (row["attempts"], row["sent_at"], row["failed_at"], row["later"]) == (
        1,
        None,
        None,
        True,
    )
