"""The delivery log: routes 28-31 (FR-LOG-01, FR-LOG-02, FR-LOG-06).

Read-only. Every call first finds the application (404 if it is unknown or archived), and the
message or endpoint inside it, so one application's IDs never reach another's log. A sealed
body (FR-SEC-05) is opened after the transaction closes.
"""

from dataclasses import replace
from datetime import datetime

from webhooks.core.errors import NotFoundError
from webhooks.domain.logs import (
    Attempt,
    AttemptStatus,
    MessageDetail,
    MessageFilter,
    MessageSummary,
)
from webhooks.domain.ports import After, Repositories, SecretCipher, UnitOfWork
from webhooks.domain.secrets import body_context


class LogService:
    def __init__(self, uow: UnitOfWork, cipher: SecretCipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def messages(
        self, tenant_id: str, app_ref: str, where: MessageFilter, limit: int, after: After
    ) -> list[MessageSummary]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app_id = await _app_id(repos, app_ref)
            return await repos.logs.list_messages(app_id, where, limit, after)

    async def message(self, tenant_id: str, app_ref: str, message_id: str) -> MessageDetail:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            found = await _message(repos, await _app_id(repos, app_ref), message_id)
        if found.sealed is None:
            return found
        body = await self._cipher.open(found.sealed, body_context(tenant_id, found.summary.id))
        return replace(found, body=body, sealed=None)

    async def message_attempts(
        self, tenant_id: str, app_ref: str, message_id: str, limit: int, after: After
    ) -> list[Attempt]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            # shortcut: reads the body only to prove the message is this app's; add an exists
            # query if the M7 list benchmark shows it
            await _message(repos, await _app_id(repos, app_ref), message_id)
            return await repos.logs.list_attempts(message_id=message_id, limit=limit, after=after)

    async def endpoint_attempts(
        self,
        tenant_id: str,
        app_ref: str,
        endpoint_id: str,
        status: AttemptStatus | None,
        since: datetime | None,
        limit: int,
        after: After,
    ) -> list[Attempt]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            if await repos.endpoints.get(await _app_id(repos, app_ref), endpoint_id) is None:
                raise NotFoundError("Endpoint not found.")
            return await repos.logs.list_attempts(
                endpoint_id=endpoint_id, status=status, since=since, limit=limit, after=after
            )


async def _app_id(repos: Repositories, app_ref: str) -> str:
    app = await repos.applications.get(app_ref)
    if app is None:
        raise NotFoundError("Application not found.")
    return app.id


async def _message(repos: Repositories, app_id: str, message_id: str) -> MessageDetail:
    found = await repos.logs.get_message(app_id, message_id)
    if found is None:
        raise NotFoundError("Message not found.")
    return found
