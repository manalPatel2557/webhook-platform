"""SMTP mailer for failure notices (FR-END-06): Mailpit in development, any SMTP server in
production. Configured by WEBHOOK_SMTP_HOST, _PORT (587), _USER, _PASSWORD_FILE, _FROM and
_STARTTLS (true). smtplib blocks, so each send runs in a thread with a timeout."""

import asyncio
import os
import smtplib
from collections.abc import Sequence
from email.message import EmailMessage
from pathlib import Path


class SmtpMailer:
    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        *,
        user: str | None = None,
        password: str | None = None,
        starttls: bool = True,
    ) -> None:
        self._host, self._port, self._sender = host, port, sender
        self._user, self._password, self._starttls = user, password, starttls

    @classmethod
    def from_env(cls) -> "SmtpMailer | None":
        host = os.environ.get("WEBHOOK_SMTP_HOST")
        if not host:
            return None
        password_file = os.environ.get("WEBHOOK_SMTP_PASSWORD_FILE")
        return cls(
            host,
            int(os.environ.get("WEBHOOK_SMTP_PORT", "587")),
            os.environ.get("WEBHOOK_SMTP_FROM", "webhooks@localhost"),
            user=os.environ.get("WEBHOOK_SMTP_USER") or None,
            password=Path(password_file).read_text().strip() if password_file else None,
            starttls=os.environ.get("WEBHOOK_SMTP_STARTTLS", "true") == "true",
        )

    async def send(self, to: Sequence[str], subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self._sender, ", ".join(to), subject
        message.set_content(body)
        await asyncio.to_thread(self._send, message)

    def _send(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self._host, self._port, timeout=15) as smtp:
            if self._starttls:
                smtp.starttls()
            if self._user and self._password:
                smtp.login(self._user, self._password)
            smtp.send_message(message)
