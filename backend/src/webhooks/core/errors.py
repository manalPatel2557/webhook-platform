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
