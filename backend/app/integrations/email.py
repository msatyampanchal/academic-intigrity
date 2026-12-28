"""Transactional email. Links put tokens in the URL fragment, which browsers never send to a server."""

import json
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage

from app.core.config import get_settings

TEMPLATES: dict[str, tuple[str, str]] = {
    "verify_email": (
        "Confirm your email address",
        "Hello {name},\n\nConfirm your email address to start using {platform}:\n\n"
        "{base}/verify-email#token={token}\n\n"
        "The link works once and expires in 24 hours. If you did not create an account, ignore this email.",
    ),
    "already_registered": (
        "You already have an account",
        "Hello {name},\n\nSomeone, probably you, tried to register with this address. You already have an "
        "account.\n\nSign in: {base}/login\nReset your password: {base}/forgot-password\n\n"
        "If this was not you, no action is needed.",
    ),
    "reset_password": (
        "Reset your password",
        "Hello {name},\n\nChoose a new password:\n\n{base}/reset-password#token={token}\n\n"
        "The link works once and expires in 1 hour. If you did not ask for this, ignore this email; "
        "your password has not changed.",
    ),
    "security_notice": (
        "A security setting on your account changed",
        "Hello {name},\n\n{event}\n\nIf this was not you, reset your password now: {base}/forgot-password",
    ),
    "invitation": (
        "{inviter} invited you to {organisation}",
        "Hello,\n\n{inviter} invited you to join {organisation} on {platform} as: {role}.\n\n"
        "Accept: {base}/accept-invite#token={token}\n\n"
        "The invitation expires in 7 days and only works for the address this email was sent to.",
    ),
}


def send(to: str, template: str, context: dict[str, str]) -> None:
    s = get_settings()
    subject, body = TEMPLATES[template]
    values = {"platform": s.platform_name, "base": s.public_url.rstrip("/"), **context}
    # Names are user input: a newline must not be able to start a new header.
    subject = " ".join(subject.format(**values).split())
    body = body.format(**values)

    if s.email_backend == "file":
        s.email_file_path.mkdir(parents=True, exist_ok=True)
        path = s.email_file_path / f"{time.time_ns()}-{uuid.uuid4().hex[:8]}.json"
        path.write_text(json.dumps({"to": to, "template": template, "subject": subject, "body": body}))
        return

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        if s.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if s.smtp_username:
            smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
        smtp.send_message(msg)
