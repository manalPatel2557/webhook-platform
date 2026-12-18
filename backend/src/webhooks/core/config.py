"""Start-up configuration check (FR-OPS-06): every invalid setting is named, then the process exits.

Each process passes the settings it needs; any other known setting is checked only if set.
Values are never printed: some are secrets or URLs with passwords (FR-OPS-07).
"""

import os
from collections.abc import Callable, Mapping
from pathlib import Path


def _int(low: int, high: int) -> Callable[[str], bool]:
    return lambda v: v.isdigit() and low <= int(v) <= high


def _prefix(*schemes: str) -> Callable[[str], bool]:
    return lambda v: v.startswith(schemes)


def _file(v: str) -> bool:
    return Path(v).is_file()


def _bool(v: str) -> bool:
    return v in ("true", "false")


RULES: dict[str, tuple[Callable[[str], bool], str]] = {
    "WEBHOOK_ARCHIVE_S3_ALLOW_PRIVATE": (_bool, "true or false"),
    "WEBHOOK_ARCHIVE_S3_URL": (_prefix("http://", "https://"), "an http(s):// URL"),
    "WEBHOOK_APP_DATABASE_URL": (_prefix("postgresql"), "a postgresql+asyncpg:// URL"),
    "WEBHOOK_WORKER_DATABASE_URL": (_prefix("postgresql"), "a postgresql+asyncpg:// URL"),
    "WEBHOOK_OWNER_DATABASE_URL": (_prefix("postgresql"), "a postgresql+asyncpg:// URL"),
    "WEBHOOK_CURSOR_KEY": (lambda v: len(v) >= 32, "at least 32 characters"),
    "WEBHOOK_DEV_MODE": (_bool, "true or false"),
    "WEBHOOK_EGRESS_PROXY_URL": (_prefix("http://", "https://"), "an http(s):// URL"),
    "WEBHOOK_KAFKA_DESTINATIONS": (_bool, "true or false"),
    "WEBHOOK_KEY_PROVIDER": (lambda v: v in ("local", "openbao"), "local or openbao"),
    "WEBHOOK_MASTER_KEY_FILE": (_file, "an existing file"),
    "WEBHOOK_MAX_IN_FLIGHT_REQUESTS": (_int(1, 10000), "a whole number 1-10000"),
    "WEBHOOK_OPENBAO_URL": (_prefix("http://", "https://"), "an http(s):// URL"),
    "WEBHOOK_OPENBAO_TOKEN_FILE": (_file, "an existing file"),
    "WEBHOOK_PUBLIC_URL": (_prefix("http://", "https://"), "an http(s):// URL"),
    "WEBHOOK_QUEUE_BACKEND": (lambda v: v in ("postgres", "kafka"), "postgres or kafka"),
    "WEBHOOK_RETENTION_DAYS": (_int(1, 90), "a whole number 1-90"),
    "WEBHOOK_RETRY_CLASSES_FILE": (_file, "an existing file"),
    "WEBHOOK_SMTP_PORT": (_int(1, 65535), "a port number"),
    "WEBHOOK_SMTP_STARTTLS": (_bool, "true or false"),
    "WEBHOOK_SMTP_PASSWORD_FILE": (_file, "an existing file"),
    "WEBHOOK_VALKEY_URL": (_prefix("redis://", "rediss://"), "a redis:// URL"),
    "WEBHOOK_WORKER_HEALTH_PORT": (_int(1, 65535), "a port number"),
    "WEBHOOK_WORKER_METRICS_PORT": (_int(1, 65535), "a port number"),
}


def key_settings(env: Mapping[str, str] | None = None) -> list[str]:
    """What the chosen key provider needs (FR-SEC-06)."""
    env = os.environ if env is None else env
    if env.get("WEBHOOK_KEY_PROVIDER") == "openbao":
        return ["WEBHOOK_OPENBAO_URL", "WEBHOOK_OPENBAO_TOKEN_FILE"]
    return ["WEBHOOK_MASTER_KEY_FILE"]


def problems(required: list[str], env: Mapping[str, str] | None = None) -> list[str]:
    """One line per missing or invalid setting, naming it and what it should be."""
    env = os.environ if env is None else env
    found = []
    for name in required:
        if not env.get(name):
            found.append(f"{name} is not set")
    for name, (valid, expected) in RULES.items():
        value = env.get(name)
        if value and not valid(value):
            found.append(f"{name} must be {expected}")
    if env.get("WEBHOOK_EGRESS_PROXY_URL") and env.get("WEBHOOK_KAFKA_DESTINATIONS") == "true":
        found.append(
            "WEBHOOK_KAFKA_DESTINATIONS must be false with WEBHOOK_EGRESS_PROXY_URL:"
            " Kafka records cannot pass through the egress proxy"
        )
    return found


def check(required: list[str]) -> None:
    """Exit with every problem named (FR-OPS-06), before anything connects."""
    found = problems(required)
    if found:
        raise SystemExit("Invalid configuration:\n  " + "\n  ".join(found))
