"""Email delivery backends: `console` (log only) and `smtp` (Mailpit in development)."""

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import get_settings

log = logging.getLogger(__name__)


class EmailSender(Protocol):
    def __call__(self, *, to: str, subject: str, body: str, message_id: str) -> None: ...


def console_sender(*, to: str, subject: str, body: str, message_id: str) -> None:
    log.info("email.console", extra={"to": to, "subject": subject, "message_id": message_id})


def smtp_sender(*, to: str, subject: str, body: str, message_id: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    # Stable id per notification: a real provider could de-duplicate an at-least-once resend.
    message["Message-ID"] = f"<{message_id}@bookease>"
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.send_message(message)


def get_sender() -> EmailSender:
    return smtp_sender if get_settings().email_backend == "smtp" else console_sender
