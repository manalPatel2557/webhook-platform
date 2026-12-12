"""Replay one message: route 32 (FR-LOG-03, DR-07, FR-END-09).

A replay never edits the message: it adds a pending job per target endpoint, linked to that
endpoint's newest job for the message, and the worker sends the same stored bytes with the
same `webhook-id`, so a receiver that already processed it can skip it. The targets are the
endpoints that originally got a job for the message, never today's subscriptions.
"""

from webhooks.core.errors import EndpointDisabledError, FieldError, NotFoundError
from webhooks.domain.accounts import Principal
from webhooks.domain.audit import AuditEvent
from webhooks.domain.ports import UnitOfWork


class ReplayService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def replay(
        self,
        who: Principal,
        app_ref: str,
        message_id: str,
        endpoint_id: str | None,
        request_id: str | None,
    ) -> list[tuple[str, str]]:
        """(endpoint, new job) per replay. With no endpoint, every original endpoint that
        still exists and is enabled; with one, it must be one of them and enabled."""
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            if app is None or await repos.logs.get_message(app.id, message_id) is None:
                raise NotFoundError("Message not found.")
            originals = await repos.jobs.originals(message_id)
            if endpoint_id is not None and endpoint_id not in originals:
                raise FieldError(
                    "That endpoint never received this message.",
                    [
                        {
                            "field": "endpoint_id",
                            "code": "not_delivered",
                            "message": "Replay goes only to endpoints that got the message.",
                        }
                    ],
                )
            targets = {}
            for endpoint in [endpoint_id] if endpoint_id else list(originals):
                found = await repos.endpoints.get(app.id, endpoint)
                if found is not None and found.enabled:
                    targets[endpoint] = originals[endpoint]
                elif endpoint_id is not None:  # named on purpose: say why nothing happens
                    raise EndpointDisabledError("The endpoint is disabled or deleted.")
            created = await repos.jobs.add_replays(message_id, targets)
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "message.replayed",
                    "message",
                    message_id,
                    request_id,
                )
            )
        return created
