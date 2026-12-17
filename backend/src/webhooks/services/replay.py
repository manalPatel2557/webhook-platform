"""Replay one message: route 32 (FR-LOG-03, DR-07, FR-END-09).

A replay never edits the message: it adds a pending job per target endpoint, linked to that
endpoint's newest job for the message, and the worker sends the same stored bytes with the
same `webhook-id`, so a receiver that already processed it can skip it. The targets are the
endpoints that originally got a job for the message, never today's subscriptions.
"""

import json
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from webhooks.core.clock import Clock, SystemClock
from webhooks.core.errors import EndpointDisabledError, FieldError, NotFoundError
from webhooks.core.ids import new_id
from webhooks.domain.accounts import Principal
from webhooks.domain.audit import AuditEvent
from webhooks.domain.endpoints import Endpoint
from webhooks.domain.logs import REPLAY_STATUSES, ReplayTask
from webhooks.domain.messages import JobSpec
from webhooks.domain.ports import Repositories, SecretCipher, UnitOfWork
from webhooks.domain.secrets import body_context
from webhooks.domain.transform import TransformError, build_transformed_envelope


class ReplayService:
    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock | None = None,
        cipher: SecretCipher | None = None,
    ) -> None:
        self._uow = uow
        self._clock = clock or SystemClock()
        self._cipher = cipher

    async def replay_endpoint(
        self,
        who: Principal,
        app_ref: str,
        endpoint_id: str,
        since: datetime,
        statuses: Sequence[str] | None,
        request_id: str | None,
    ) -> ReplayTask:
        """FR-LOG-04: a background task replays the endpoint's dead or cancelled messages
        since `since`, page by page; the worker works through it."""
        task = ReplayTask(
            new_id("rpl"),
            endpoint_id,
            since,
            sorted(set(statuses or REPLAY_STATUSES)),
            "pending",
            0,
            self._clock.now(),
            None,
        )
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            app = await repos.applications.get(app_ref)
            endpoint = await repos.endpoints.get(app.id, endpoint_id) if app else None
            if endpoint is None:
                raise NotFoundError("Endpoint not found.")
            if not endpoint.enabled:
                raise EndpointDisabledError("The endpoint is disabled.")
            await repos.replay_tasks.add(task, who.actor_id)
            await repos.audit.append(
                AuditEvent(
                    who.tenant_id,
                    who.actor_type,
                    who.actor_id,
                    "endpoint.replay_requested",
                    "replay_task",
                    task.id,
                    request_id,
                )
            )
        return task

    async def task(self, who: Principal, task_id: str) -> ReplayTask:
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            task = await repos.replay_tasks.get(task_id)
        if task is None:
            raise NotFoundError("Replay task not found.")
        return task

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
            msg = await repos.logs.get_message(app.id, message_id) if app else None
            if app is None or msg is None:
                raise NotFoundError("Message not found.")
            tenant = await repos.tenants.get(who.tenant_id)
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
            targets: dict[str, str] = {}
            target_eps: list[Endpoint] = []
            for endpoint in [endpoint_id] if endpoint_id else list(originals):
                found = await repos.endpoints.get(app.id, endpoint)
                if found is not None and found.enabled:
                    targets[endpoint] = originals[endpoint]
                    target_eps.append(found)
                elif endpoint_id is not None:  # named on purpose: say why nothing happens
                    raise EndpointDisabledError("The endpoint is disabled or deleted.")
            if not any(ep.transform is not None for ep in target_eps):
                created = await repos.jobs.add_replays(message_id, targets)
                await self._audit_replay(repos, who, message_id, request_id)
                return created

        raw_msg = msg.body
        if msg.sealed is not None and self._cipher is not None:
            raw_msg = await self._cipher.open(msg.sealed, body_context(who.tenant_id, message_id))
        envelope = json.loads(raw_msg, parse_float=Decimal)
        msg_data: dict[str, object] = envelope["data"]
        specs: list[JobSpec] = []
        encrypt = tenant is not None and tenant.encrypt_payloads and self._cipher is not None
        for ep in target_eps:
            job_id = new_id("job")
            if ep.transform is None:
                specs.append(JobSpec(job_id, ep.id))
                continue
            try:
                job_body = build_transformed_envelope(
                    msg.summary.event_type, msg.summary.created_at, ep.transform, msg_data
                )
            except TransformError:
                specs.append(JobSpec(job_id, ep.id, failed_error_class="transform_error"))
                continue
            sealed_job = (
                await self._cipher.seal(job_body, body_context(who.tenant_id, job_id))
                if encrypt and self._cipher is not None
                else None
            )
            specs.append(
                JobSpec(job_id, ep.id, body=job_body, body_size=len(job_body), sealed=sealed_job)
            )
        async with self._uow.begin(tenant_id=who.tenant_id) as repos:
            created = await repos.jobs.add_replays(message_id, targets, specs)
            await self._audit_replay(repos, who, message_id, request_id)
        return created

    @staticmethod
    async def _audit_replay(
        repos: Repositories, who: Principal, message_id: str, request_id: str | None
    ) -> None:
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
