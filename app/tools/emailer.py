"""Email notifier with a JSONL mock log."""

import json
import smtplib
from email.message import EmailMessage
from pathlib import Path

from app.config import settings


def _mock_file() -> Path:
    path = settings.data_path / "mock_email.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def send_email(subject: str, body: str, recipients: list[str]) -> dict:
    if settings.EMAIL_MOCK:
        entry = {"subject": subject, "body": body, "to": recipients}
        with _mock_file().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"ok": True, "mode": "mock", "to": recipients}

    if not recipients:
        return {"ok": False, "mode": "live", "error": "no recipients"}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.EMAIL_FROM
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
        server.starttls()
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
    return {"ok": True, "mode": "live", "to": recipients}
