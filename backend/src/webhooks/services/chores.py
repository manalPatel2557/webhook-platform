"""The worker's frequent chores: bulk replay pages (FR-LOG-04) and failure notices (FR-END-06).

Each pass asks which tenants have an open replay task or a due notice, then for each tenant
runs a few replay pages, each in its own short transaction, and sends its due notices. An
email is sent outside any transaction (FR-DEL-14 applies to SMTP as much as to HTTP): a
notice is claimed (its next try pushed out by a lease), sent, then marked sent or failed.
A crash between sending and marking can send one notice twice; never zero times.
"""

import json
import logging
from decimal import Decimal

from webhooks.core.ids import new_id
from webhooks.domain.logs import REPLAY_PAGE, ReplayPage
from webhooks.domain.messages import JobSpec
from webhooks.domain.notices import NOTICE_BATCH, NOTICE_LEASE, NOTICE_TRIES, render, retry_delay
from webhooks.domain.ports import Mailer, SecretCipher, UnitOfWork
from webhooks.domain.secrets import body_context
from webhooks.domain.transform import TransformError, build_transformed_envelope

log = logging.getLogger(__name__)

PAGES_PER_PASS = 4  # per tenant, so one huge replay cannot starve the others


class ChoreService:
    def __init__(
        self, uow: UnitOfWork, mailer: Mailer | None, cipher: SecretCipher | None = None
    ) -> None:
        self._uow = uow
        self._mailer = mailer
        self._cipher = cipher

    async def run_once(self) -> None:
        async with self._uow.begin() as repos:
            tenants = await repos.maintenance.chore_tenants()
        for tenant_id in tenants:
            try:
                await self._replay(tenant_id)
                await self._notify(tenant_id)
            except Exception:  # one tenant's failure must not stop the others
                log.exception("Chores failed", extra={"tenant_id": tenant_id})

    async def _replay(self, tenant_id: str) -> None:
        for _ in range(PAGES_PER_PASS):
            page: ReplayPage | None = None
            if self._cipher is not None:
                async with self._uow.begin(tenant_id=tenant_id) as repos:
                    page = await repos.replay_tasks.peek_page(REPLAY_PAGE)
            specs: dict[str, JobSpec] | None = None
            expected = None
            if (
                page is not None
                and page.transform is not None
                and (page.encrypt_payloads or any(item.sealed is not None for item in page.items))
            ):
                specs = await self._build_specs(tenant_id, page)
                expected = (page.task_id, page.cursor_at, page.cursor_id)
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                if await repos.replay_tasks.run_page(REPLAY_PAGE, specs, expected) is None:
                    return

    async def _build_specs(self, tenant_id: str, page: ReplayPage) -> dict[str, JobSpec]:
        assert page.transform is not None
        out: dict[str, JobSpec] = {}
        for item in page.items:
            job_id = new_id("job")
            raw = item.body
            if item.sealed is not None and self._cipher is not None:
                raw = await self._cipher.open(item.sealed, body_context(tenant_id, item.message_id))
            envelope = json.loads(raw, parse_float=Decimal)
            try:
                transformed = build_transformed_envelope(
                    item.event_type, item.message_created_at, page.transform, envelope["data"]
                )
            except TransformError:
                out[item.original_job_id] = JobSpec(
                    job_id, page.endpoint_id, failed_error_class="transform_error"
                )
                continue
            sealed = (
                await self._cipher.seal(transformed, body_context(tenant_id, job_id))
                if page.encrypt_payloads and self._cipher is not None
                else None
            )
            out[item.original_job_id] = JobSpec(
                job_id,
                page.endpoint_id,
                body=transformed,
                body_size=len(transformed),
                sealed=sealed,
            )
        return out

    async def _notify(self, tenant_id: str) -> None:
        if self._mailer is None:
            return  # no SMTP configured: notices wait and the portal still shows them
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            notices = await repos.notices.claim_due(NOTICE_BATCH, NOTICE_LEASE)
            recipients = await repos.notices.recipients(tenant_id) if notices else []
        for notice in notices:
            try:
                if recipients:
                    await self._mailer.send(recipients, *render(notice))
            except Exception:
                log.warning("Notice email failed", extra={"tenant_id": tenant_id})
                retry = retry_delay(notice.attempts) if notice.attempts < NOTICE_TRIES else None
                async with self._uow.begin(tenant_id=tenant_id) as repos:
                    await repos.notices.failed(notice.id, retry)
                continue
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                await repos.notices.sent(notice.id)
