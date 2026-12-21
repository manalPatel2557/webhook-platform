"""Error types for the platform.

Every error the platform raises on purpose derives from WebhookError and carries a stable
`code`. The API layer maps these codes to the one error shape of FR-API-01 (design C.8.3).
"""


class WebhookError(Exception):
    """An expected failure with a stable, machine-readable code.

    `details` lists per-field problems, each {"field", "code", "message"} (C.8.3).
    """

    code = "internal_error"

    def __init__(self, message: str = "", details: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.details = details


class ConflictError(WebhookError):
    """The ID, external ID, name or email already exists (FR-API-03)."""

    code = "conflict"


class UnauthenticatedError(WebhookError):
    """Missing, malformed, unknown, revoked or expired credential."""

    code = "unauthenticated"


class InvalidCredentialsError(WebhookError):
    """Login failed; never says whether the email or the password was wrong."""

    code = "invalid_credentials"


class ForbiddenError(WebhookError):
    """Authenticated, but the key lacks the scope, the user the role, or a key called a
    session-only route."""

    code = "forbidden"


class NotAMemberError(WebhookError):
    """X-Tenant-Id names a tenant the user does not belong to, or one being deleted."""

    code = "not_a_member"


class NotFoundError(WebhookError):
    """No such resource in this tenant; another tenant's resource looks the same (C.8.2)."""

    code = "not_found"


class BadRequestError(WebhookError):
    """The request is well-formed JSON but missing something the route needs."""

    code = "bad_request"


class InvalidCursorError(WebhookError):
    """A cursor that was forged, malformed or expired (FR-API-02)."""

    code = "invalid_cursor"


class CursorMismatchError(WebhookError):
    """A valid cursor used with other filters or sort (FR-API-02)."""

    code = "cursor_mismatch"


class UrlNotAllowedError(WebhookError):
    """The endpoint URL fails the SSRF checks of FR-END-02; `details` says which."""

    code = "url_not_allowed"


class HttpsRequiredError(WebhookError):
    """An http URL outside development mode (FR-END-10)."""

    code = "https_required"


class UnknownEventTypeError(WebhookError):
    """An event type that is not registered, or archived (DB-02)."""

    code = "unknown_event_type"


class KeyProviderUnavailableError(WebhookError):
    """The key provider cannot unwrap a data key right now (T4): the delivery is deferred
    without using up an attempt (FR-SEC-06)."""

    code = "unavailable"


class SecretUnsealError(WebhookError):
    """A sealed secret cannot be opened because its wrapping master key is not loaded."""

    code = "key_unavailable"


class SecretCorruptError(WebhookError):
    """A sealed value fails its integrity check: the stored bytes or their context changed.
    Opening it again cannot succeed, so the delivery dead-letters (P1-02)."""

    code = "unsealable"


class TransientDatabaseError(WebhookError):
    """A deadlock, lock timeout or lost connection: the transaction rolled back, so retrying
    it is safe when every write is fenced (C.5.6). The API answers 503."""

    code = "unavailable"


class IdempotencyConflictError(WebhookError):
    """The idempotency key was used for a different request (FR-ING-02)."""

    code = "idempotency_conflict"


class PayloadTooLargeError(WebhookError):
    """The envelope is above the size limit (FR-ING-05, DR-04)."""

    code = "payload_too_large"


class EndpointDisabledError(WebhookError):
    """A replay targets a disabled endpoint (FR-END-09, C.8.3)."""

    code = "endpoint_disabled"


class FieldError(WebhookError):
    """One field is valid in form but not in meaning; `details` names it (C.8.3)."""

    code = "validation_failed"


class QuotaExceededError(WebhookError):
    """The application already has the maximum number of endpoints (FR-ING-04)."""

    code = "quota_exceeded"


class PlanLimitError(WebhookError):
    """The tenant's plan limit was reached for messages, applications or endpoints (FR-BIL-02)."""

    code = "plan_limit"
