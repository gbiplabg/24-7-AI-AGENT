"""
Notification service.
Supports three channels (in priority order if configured):
  1. Email (SMTP)
  2. Telegram bot
  3. Console (always-on fallback)
"""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings
from app.utils.logger import app_logger


# ── Console ───────────────────────────────────────────────────────────────────

def _console_alert(subject: str, body: str) -> None:
    line = "═" * 60
    app_logger.info(
        "\n%s\n📬  FINANCE ALERT: %s\n%s\n%s\n%s",
        line, subject, line, body, line,
    )


# ── Email SMTP ────────────────────────────────────────────────────────────────

def _send_email(subject: str, body: str) -> None:
    if not settings.notify_email or not settings.email_address:
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[FileMail Alert] {subject}"
        msg["From"] = settings.email_address
        msg["To"] = settings.notify_email
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(settings.smtp_server, settings.smtp_port) as s:
            s.ehlo()
            s.starttls()
            s.login(settings.email_address, settings.email_password)
            s.sendmail(settings.email_address, [settings.notify_email], msg.as_string())
        app_logger.info("Email notification sent to %s", settings.notify_email)
    except Exception as exc:
        app_logger.error("SMTP notification failed: %s", exc)


# ── Telegram ──────────────────────────────────────────────────────────────────

def _send_telegram(subject: str, body: str) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return
    try:
        import asyncio
        from telegram import Bot

        text = f"📊 *{subject}*\n\n{body}"

        async def _send():
            bot = Bot(token=settings.telegram_bot_token)
            await bot.send_message(
                chat_id=settings.telegram_chat_id,
                text=text,
                parse_mode="Markdown",
            )

        asyncio.run(_send())
        app_logger.info("Telegram notification sent")
    except Exception as exc:
        app_logger.error("Telegram notification failed: %s", exc)




"""
Notification service for file-check results.

send_file_found()   — ✅ called when all mentioned files are in the registry
send_file_missing() — ❌ called when one or more files are NOT in the registry
"""


import logging
from app.services.email_service import email_service   #
app_logger = logging.getLogger(__name__)


def send_file_found(email: dict, found: list[str]) -> None:
    """Notify the user that every file referenced in the email is present."""
    subject = f"✅ File Check Passed — {email.get('subject', 'No Subject')}"
    body = (
        f"Hello,\n\n"
        f"The following file(s) mentioned in the email below were found "
        f"in the registry and are confirmed present:\n\n"
        + "\n".join(f"  • {f}" for f in found)
        + f"\n\nOriginal email subject : {email.get('subject')}"
        f"\nFrom                   : {email.get('sender')}"
        f"\n\nYou're good to go! ✅\n"
    )
    _send(subject, body)


def send_file_missing(email: dict, missing: list[str], found: list[str]) -> None:
    """Alert the user that one or more files referenced in the email are missing."""
    subject = f"❌ File(s) Missing — {email.get('subject', 'No Subject')}"
    body = (
        f"Hello,\n\n"
        f"The following file(s) mentioned in the email below were NOT found "
        f"in the registry:\n\n"
        + "\n".join(f"  ✗ {f}" for f in missing)
        + (
            (
                "\n\nThe following file(s) WERE found:\n\n"
                + "\n".join(f"  ✓ {f}" for f in found)
            ) if found else ""
        )
        + f"\n\nOriginal email subject : {email.get('subject')}"
        f"\nFrom                   : {email.get('sender')}"
        f"\n\nPlease locate or upload the missing file(s) and try again.\n"
    )
    _send(subject, body)


# def _send(subject: str, body: str) -> None:
#     try:
#         email_service.send(subject=subject, body=body)
#         app_logger.info("Notification sent: %s", subject)
#     except Exception as exc:
#         app_logger.error("Failed to send notification '%s': %s", subject, exc)


def _send(subject: str, body: str) -> None:
    try:
        # Always log to console
        _console_alert(subject, body)

        # Send via SMTP email
        _send_email(subject, body)

        # Send via Telegram (optional)
        _send_telegram(subject, body)

        app_logger.info("Notification sent: %s", subject)

    except Exception as exc:
        app_logger.error("Failed to send notification '%s': %s", subject, exc)



# ── Public API ────────────────────────────────────────────────────────────────

# def send_finance_alert(email_record: dict, extraction: dict) -> None:
#     """
#     Send a finance alert via all configured channels.
#     email_record  – raw email dict
#     extraction    – FinanceExtraction dict
#     """
#     subject = f"Finance email detected: {email_record.get('subject', 'No subject')}"

#     lines = [
#         f"From    : {email_record.get('sender', 'Unknown')}",
#         f"Subject : {email_record.get('subject', '')}",
#         f"Category: {extraction.get('category', 'N/A')}",
#         f"Amount  : {extraction.get('currency', '')} {extraction.get('amount', 'N/A')}",
#         f"Urgency : {extraction.get('urgency', 'N/A')}",
#         f"Summary : {extraction.get('summary', '')}",
#     ]

#     if extraction.get("fraud_indicators"):
#         lines.append("⚠️  Fraud indicators: " + ", ".join(extraction["fraud_indicators"]))

#     body = "\n".join(lines)

#     _console_alert(subject, body)
#     _send_email(subject, body)
#     _send_telegram(subject, body)