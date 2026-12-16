"""FR-END-06: the SMTP mailer is configured from the environment and logs in only when told."""

from email.message import EmailMessage
from pathlib import Path
from typing import ClassVar

import pytest

from webhooks.integrations import mailer
from webhooks.integrations.mailer import SmtpMailer


class _Smtp:
    sessions: ClassVar[list["_Smtp"]] = []

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.opened = (host, port, timeout)
        self.calls: list[str] = []
        self.sent: EmailMessage | None = None
        _Smtp.sessions.append(self)

    def __enter__(self) -> "_Smtp":
        return self

    def __exit__(self, *exc: object) -> None:
        pass

    def starttls(self) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login {user}")

    def send_message(self, message: EmailMessage) -> None:
        self.sent = message


@pytest.fixture(autouse=True)
def smtp(monkeypatch: pytest.MonkeyPatch) -> type[_Smtp]:
    _Smtp.sessions = []
    monkeypatch.setattr(mailer.smtplib, "SMTP", _Smtp)
    for name in ("HOST", "PORT", "USER", "PASSWORD_FILE", "FROM", "STARTTLS"):
        monkeypatch.delenv(f"WEBHOOK_SMTP_{name}", raising=False)
    return _Smtp


def test_no_host_means_no_mailer() -> None:
    assert SmtpMailer.from_env() is None


async def test_from_env_reads_the_password_file_and_logs_in(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    secret = tmp_path / "smtp_password"
    secret.write_text("s3cret\n")
    monkeypatch.setenv("WEBHOOK_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("WEBHOOK_SMTP_USER", "hooks")
    monkeypatch.setenv("WEBHOOK_SMTP_PASSWORD_FILE", str(secret))
    monkeypatch.setenv("WEBHOOK_SMTP_FROM", "alerts@example.com")
    sender = SmtpMailer.from_env()
    assert sender is not None
    await sender.send(["a@example.com", "b@example.com"], "Endpoint failing", "Details")

    [session] = _Smtp.sessions
    assert session.opened == ("smtp.example.com", 587, 15)
    assert session.calls == ["starttls", "login hooks"]
    assert session.sent is not None
    assert session.sent["To"] == "a@example.com, b@example.com"
    assert session.sent["From"] == "alerts@example.com"
    assert session.sent.get_content().strip() == "Details"


async def test_mailpit_style_server_gets_no_tls_and_no_login(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEBHOOK_SMTP_HOST", "mailpit")
    monkeypatch.setenv("WEBHOOK_SMTP_PORT", "1025")
    monkeypatch.setenv("WEBHOOK_SMTP_STARTTLS", "false")
    sender = SmtpMailer.from_env()
    assert sender is not None
    await sender.send(["a@example.com"], "s", "b")
    [session] = _Smtp.sessions
    assert session.opened == ("mailpit", 1025, 15)
    assert session.calls == []
