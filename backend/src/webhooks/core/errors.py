"""Base error type for the platform.

Every error the platform raises on purpose derives from WebhookError and carries a stable
`code`. The API layer (M3) maps these codes to the one error shape of FR-API-01.
"""


class WebhookError(Exception):
    """An expected failure with a stable, machine-readable code."""

    code = "internal_error"
