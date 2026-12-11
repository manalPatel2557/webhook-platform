"""Error types for the platform.

Every error the platform raises on purpose derives from WebhookError and carries a stable
`code`. The API layer maps these codes to the one error shape of FR-API-01 (design C.8.3).
"""


class WebhookError(Exception):
    """An expected failure with a stable, machine-readable code."""

    code = "internal_error"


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
