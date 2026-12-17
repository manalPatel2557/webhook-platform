"""Manage and ingest inbound webhook sources (FR-INB-01 to FR-INB-03)."""

import base64
import binascii
import secrets

from webhooks.core.clock import Clock
from webhooks.core.errors import FieldError, NotFoundError, UnknownEventTypeError
from webhooks.core.ids import new_id
from webhooks.domain.inbound import (
    ENCODINGS,
    INBOUND_SCHEMES,
    SCHEME_HMAC_SHA256,
    SCHEME_STANDARD_V1,
    InboundSource,
    StoredInboundSource,
    inbound_idempotency_key,
)
from webhooks.domain.messages import Accepted
from webhooks.domain.ports import (
    After,
    InboundVerifier,
    Repositories,
    SecretCipher,
    UnitOfWork,
)
from webhooks.domain.secrets import PREFIX, SECRET_BYTES, format_secret, inbound_context
from webhooks.services.ingestion import IngestionService


def _prepare_secret(scheme: str, secret: str | None) -> tuple[bytes, str]:
    if scheme == SCHEME_STANDARD_V1:
        if secret is None:
            raw = secrets.token_bytes(SECRET_BYTES)
            return raw, format_secret(raw)
        if secret.startswith(PREFIX):
            try:
                raw = base64.b64decode(secret.removeprefix(PREFIX), validate=True)
            except binascii.Error:
                raise FieldError(
                    "Invalid whsec_ secret.",
                    [{"field": "secret", "code": "invalid_secret", "message": "Invalid base64."}],
                ) from None
            if not raw:
                raise FieldError(
                    "Secret cannot be empty.",
                    [{"field": "secret", "code": "invalid_secret", "message": "Empty secret."}],
                )
            return raw, secret
        return secret.encode(), secret
    if secret is None:
        shown = secrets.token_urlsafe(32)
        return shown.encode(), shown
    return secret.encode(), secret


def _validate_scheme(
    scheme: str, header_name: str | None, encoding: str | None
) -> tuple[str | None, str | None]:
    if scheme not in INBOUND_SCHEMES:
        raise FieldError(
            "Unsupported inbound scheme.",
            [{"field": "scheme", "code": "invalid_scheme", "message": "Unsupported scheme."}],
        )
    if scheme == SCHEME_STANDARD_V1:
        return None, None
    problems = []
    if not header_name:
        problems.append(
            {
                "field": "header_name",
                "code": "required",
                "message": "header_name is required for hmac_sha256.",
            }
        )
    if encoding not in ENCODINGS:
        problems.append(
            {
                "field": "encoding",
                "code": "invalid_encoding",
                "message": "encoding must be hex or base64 for hmac_sha256.",
            }
        )
    if problems:
        raise FieldError("Invalid hmac_sha256 configuration.", problems)
    return header_name, encoding


class InboundService:
    def __init__(
        self,
        uow: UnitOfWork,
        cipher: SecretCipher,
        verifier: InboundVerifier,
        ingestion: IngestionService,
        clock: Clock,
    ) -> None:
        self._uow = uow
        self._cipher = cipher
        self._verifier = verifier
        self._ingestion = ingestion
        self._clock = clock

    async def create(
        self,
        tenant_id: str,
        app_ref: str,
        *,
        name: str,
        event_type: str,
        scheme: str,
        header_name: str | None,
        encoding: str | None,
        secret: str | None,
    ) -> tuple[InboundSource, str]:
        clean_header, clean_encoding = _validate_scheme(scheme, header_name, encoding)
        raw_secret, shown_secret = _prepare_secret(scheme, secret)
        now, source_id = self._clock.now(), new_id("inb")
        sealed = await self._cipher.seal(raw_secret, inbound_context(tenant_id, source_id))
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            app_id = await self._app_id(repos, app_ref)
            if await repos.event_types.get_active(event_type) is None:
                raise UnknownEventTypeError(f"{event_type} is not a registered event type.")
            source = InboundSource(
                id=source_id,
                application_id=app_id,
                name=name,
                event_type=event_type,
                scheme=scheme,
                header_name=clean_header,
                encoding=clean_encoding,
                enabled=True,
                created_at=now,
                updated_at=now,
            )
            await repos.inbound.add(source, sealed)
        return source, shown_secret

    async def list(
        self, tenant_id: str, app_ref: str, limit: int, after: After
    ) -> list[InboundSource]:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await repos.inbound.list(await self._app_id(repos, app_ref), limit, after)

    async def get(self, tenant_id: str, app_ref: str, source_id: str) -> InboundSource:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            return await self._get(repos, app_ref, source_id)

    async def update(
        self,
        tenant_id: str,
        app_ref: str,
        source_id: str,
        *,
        name: str | None = None,
        event_type: str | None = None,
        scheme: str | None = None,
        header_name: str | None = None,
        encoding: str | None = None,
        enabled: bool | None = None,
        secret: str | None = None,
    ) -> InboundSource:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            current = await self._get(repos, app_ref, source_id)
        next_scheme = scheme or current.scheme
        next_header = header_name if header_name is not None else current.header_name
        next_encoding = encoding if encoding is not None else current.encoding
        if next_scheme == SCHEME_STANDARD_V1:
            clean_header, clean_encoding = None, None
        else:
            clean_header, clean_encoding = _validate_scheme(next_scheme, next_header, next_encoding)
        sealed = None
        if secret is not None:
            raw_secret, _ = _prepare_secret(next_scheme, secret)
            sealed = await self._cipher.seal(raw_secret, inbound_context(tenant_id, source_id))
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await self._get(repos, app_ref, source_id)
            if event_type is not None and await repos.event_types.get_active(event_type) is None:
                raise UnknownEventTypeError(f"{event_type} is not a registered event type.")
            next_scheme_param = (
                next_scheme if scheme is not None or next_scheme == SCHEME_HMAC_SHA256 else None
            )
            await repos.inbound.update(
                source_id,
                name=name,
                event_type=event_type,
                scheme=next_scheme_param,
                header_name=clean_header,
                encoding=clean_encoding,
                enabled=enabled,
                secret=sealed,
            )
            return await self._get(repos, app_ref, source_id)

    async def delete(self, tenant_id: str, app_ref: str, source_id: str) -> None:
        async with self._uow.begin(tenant_id=tenant_id) as repos:
            await self._get(repos, app_ref, source_id)
            await repos.inbound.delete(source_id)

    async def verify(
        self,
        source_id: str,
        headers: dict[str, str],
        raw_body: bytes,
    ) -> tuple[StoredInboundSource, str | None]:
        """Look up an active inbound source, open its secret outside a transaction, and verify
        the sender's signature and timestamp (FR-INB-02)."""
        async with self._uow.begin() as repos:
            found = await repos.inbound.lookup(source_id)
        if found is None or not found[0].enabled:
            raise NotFoundError("Inbound source not found.")
        source, sealed = found
        secret = await self._cipher.open(sealed, inbound_context(source.tenant_id, source.id))
        sender_msg_id = self._verifier.verify(
            source.scheme,
            header_name=source.header_name,
            encoding=source.encoding,
            secret=secret,
            headers=headers,
            raw_body=raw_body,
            now=self._clock.now(),
        )
        return source, sender_msg_id

    async def ingest(
        self,
        source: StoredInboundSource,
        sender_msg_id: str | None,
        data: dict[str, object],
    ) -> tuple[Accepted, bool]:
        """Feed a verified inbound request into the normal message pipeline (FR-INB-03)."""
        idem = inbound_idempotency_key(source.id, sender_msg_id) if sender_msg_id else None
        return await self._ingestion.send(
            source.tenant_id, source.application_id, source.event_type, data, idem
        )

    @staticmethod
    async def _app_id(repos: Repositories, app_ref: str) -> str:
        app = await repos.applications.get(app_ref)
        if app is None:
            raise NotFoundError("Application not found.")
        return app.id

    async def _get(self, repos: Repositories, app_ref: str, source_id: str) -> InboundSource:
        source = await repos.inbound.get(await self._app_id(repos, app_ref), source_id)
        if source is None:
            raise NotFoundError("Inbound source not found.")
        return source
