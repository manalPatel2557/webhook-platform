"""FR-OPS-06: a start-up check names every missing or invalid setting, never its value."""

from webhooks.core.config import key_settings, problems


def test_every_problem_is_named_and_no_value_is_shown() -> None:
    env = {
        "WEBHOOK_APP_DATABASE_URL": "mysql://user:hunter2@db/x",
        "WEBHOOK_RETENTION_DAYS": "365",
        "WEBHOOK_DEV_MODE": "yes",
    }
    found = problems(["WEBHOOK_APP_DATABASE_URL", "WEBHOOK_CURSOR_KEY"], env)
    assert found == [
        "WEBHOOK_CURSOR_KEY is not set",
        "WEBHOOK_APP_DATABASE_URL must be a postgresql+asyncpg:// URL",
        "WEBHOOK_DEV_MODE must be true or false",
        "WEBHOOK_RETENTION_DAYS must be a whole number 1-90",
    ]
    assert not any("hunter2" in line for line in found)


def test_a_valid_configuration_has_no_problems() -> None:
    env = {"WEBHOOK_APP_DATABASE_URL": "postgresql+asyncpg://u:p@db/x", "WEBHOOK_SMTP_PORT": "25"}
    assert problems(["WEBHOOK_APP_DATABASE_URL"], env) == []


def test_kafka_destinations_are_refused_behind_the_egress_proxy() -> None:
    """NFR-SEC-07: they would need a direct route out, which such a worker does not have."""
    env = {"WEBHOOK_EGRESS_PROXY_URL": "https://egress-proxy:8444"}
    assert problems([], env) == []
    [problem] = problems([], {**env, "WEBHOOK_KAFKA_DESTINATIONS": "true"})
    assert problem.startswith("WEBHOOK_KAFKA_DESTINATIONS must be false")


def test_the_key_provider_decides_which_settings_are_required() -> None:
    assert key_settings({}) == ["WEBHOOK_MASTER_KEY_FILE"]
    assert key_settings({"WEBHOOK_KEY_PROVIDER": "openbao"}) == [
        "WEBHOOK_OPENBAO_URL",
        "WEBHOOK_OPENBAO_TOKEN_FILE",
    ]
