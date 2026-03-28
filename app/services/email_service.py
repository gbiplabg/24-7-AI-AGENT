"""
Email fetching via IMAP.
Returns a list of parsed EmailMessage dicts.
"""
from __future__ import annotations

import email
import hashlib
import imaplib
import re
from datetime import datetime, timezone
from email.header import decode_header, make_header
from typing import Generator

from app.config import settings
from app.utils.logger import app_logger


# ── Helpers ───────────────────────────────────────────────────────────────────

def _decode_str(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


def _header(msg: email.message.Message, key: str) -> str:
    raw = msg.get(key, "")
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def _body(msg: email.message.Message) -> str:
    """Extract plain-text body; fall back to stripping HTML tags."""
    parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            cd = str(part.get("Content-Disposition", ""))
            if ct == "text/plain" and "attachment" not in cd:
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                parts.append(_decode_str(payload).encode("latin-1", errors="replace").decode(charset, errors="replace") if payload else "")
    else:
        payload = msg.get_payload(decode=True)
        charset = msg.get_content_charset() or "utf-8"
        raw_text = _decode_str(payload) if payload else ""
        # Strip HTML if needed
        if msg.get_content_type() == "text/html":
            raw_text = re.sub(r"<[^>]+>", " ", raw_text)
        parts.append(raw_text)

    return "\n".join(parts).strip()


def _message_id(msg: email.message.Message, uid: str) -> str:
    mid = msg.get("Message-ID", uid)
    return hashlib.sha256(mid.encode()).hexdigest()[:16]


# ── IMAP client ───────────────────────────────────────────────────────────────

class IMAPEmailService:
    """Stateless IMAP client — opens / closes a connection per call."""

    def __init__(self) -> None:
        self.server = settings.imap_server
        self.port = settings.imap_port
        self.user = settings.email_address
        self.password = settings.email_password

    def _connect(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(self.server, self.port)
        conn.login(self.user, self.password)
        return conn

    def fetch_unread(self, mailbox: str = "INBOX", limit: int = 50) -> list[dict]:
        """
        Fetch unread emails and return them as structured dicts.
        Does NOT mark emails as read automatically.
        """
        if not self.user or not self.password:
            app_logger.warning("Email credentials not configured — skipping fetch.")
            return []

        results: list[dict] = []
        try:
            conn = self._connect()
            conn.select(mailbox)
            _, uid_data = conn.uid("search", None, "UNSEEN")
            uids = uid_data[0].split() if uid_data[0] else []
            uids = uids[-limit:]          # newest N

            for uid in uids:
                try:
                    _, raw = conn.uid("fetch", uid, "(RFC822)")
                    raw_email = raw[0][1]
                    msg = email.message_from_bytes(raw_email)

                    record = {
                        "uid": uid.decode(),
                        "message_id": _message_id(msg, uid.decode()),
                        "subject": _header(msg, "Subject"),
                        "sender": _header(msg, "From"),
                        "timestamp": _header(msg, "Date") or datetime.now(timezone.utc).isoformat(),
                        "body": _body(msg)[:4000],   # cap at 4k chars for LLM
                    }
                    results.append(record)
                except Exception as exc:
                    app_logger.error("Failed to parse UID %s: %s", uid, exc)

            conn.logout()
        except Exception as exc:
            app_logger.error("IMAP connection failed: %s", exc)

        app_logger.info("Fetched %d unread emails", len(results))
        return results

    def mark_as_read(self, uid: str, mailbox: str = "INBOX") -> None:
        try:
            conn = self._connect()
            conn.select(mailbox)
            conn.uid("store", uid, "+FLAGS", "\\Seen")
            conn.logout()
        except Exception as exc:
            app_logger.error("Could not mark UID %s as read: %s", uid, exc)


email_service = IMAPEmailService()
