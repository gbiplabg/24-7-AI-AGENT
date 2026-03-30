# """
# Email fetching via IMAP.
# Returns a list of parsed EmailMessage dicts.
# """
# from __future__ import annotations

# import email
# import hashlib
# import imaplib
# import re
# from datetime import datetime, timezone
# from email.header import decode_header, make_header
# from typing import Generator

# from app.config import settings
# from app.utils.logger import app_logger


# # ── Helpers ───────────────────────────────────────────────────────────────────

# def _decode_str(raw: bytes | str | None) -> str:
#     if raw is None:
#         return ""
#     if isinstance(raw, bytes):
#         return raw.decode("utf-8", errors="replace")
#     return raw


# def _header(msg: email.message.Message, key: str) -> str:
#     raw = msg.get(key, "")
#     try:
#         return str(make_header(decode_header(raw)))
#     except Exception:
#         return raw


# def _body(msg: email.message.Message) -> str:
#     """Extract plain-text body; fall back to stripping HTML tags."""
#     parts: list[str] = []
#     if msg.is_multipart():
#         for part in msg.walk():
#             ct = part.get_content_type()
#             cd = str(part.get("Content-Disposition", ""))
#             if ct == "text/plain" and "attachment" not in cd:
#                 payload = part.get_payload(decode=True)
#                 charset = part.get_content_charset() or "utf-8"
#                 parts.append(_decode_str(payload).encode("latin-1", errors="replace").decode(charset, errors="replace") if payload else "")
#     else:
#         payload = msg.get_payload(decode=True)
#         charset = msg.get_content_charset() or "utf-8"
#         raw_text = _decode_str(payload) if payload else ""
#         # Strip HTML if needed
#         if msg.get_content_type() == "text/html":
#             raw_text = re.sub(r"<[^>]+>", " ", raw_text)
#         parts.append(raw_text)

#     return "\n".join(parts).strip()


# def _message_id(msg: email.message.Message, uid: str) -> str:
#     mid = msg.get("Message-ID", uid)
#     return hashlib.sha256(mid.encode()).hexdigest()[:16]


# ── IMAP client ───────────────────────────────────────────────────────────────

# class IMAPEmailService:
#     """Stateless IMAP client — opens / closes a connection per call."""

#     def __init__(self) -> None:
#         self.server = settings.imap_server
#         self.port = settings.imap_port
#         self.user = settings.email_address
#         self.password = settings.email_password

#     def _connect(self) -> imaplib.IMAP4_SSL:
#         conn = imaplib.IMAP4_SSL(self.server, self.port)
#         conn.login(self.user, self.password)
#         return conn

#     def fetch_unread(self, mailbox: str = "INBOX", limit: int = 10) -> list[dict]:
#         """
#         Fetch unread emails and return them as structured dicts.
#         Does NOT mark emails as read automatically.
#         """
#         if not self.user or not self.password:
#             app_logger.warning("Email credentials not configured — skipping fetch.")
#             return []

#         results: list[dict] = []
#         try:
#             conn = self._connect()
#             conn.select(mailbox)
#             _, uid_data = conn.uid("search", None, "UNSEEN")
#             uids = uid_data[0].split() if uid_data[0] else []
#             # uids = uids[-limit:]
#             uids = uids[-limit:][::-1]

#             for uid in uids:
#                 try:
#                     _, raw = conn.uid("fetch", uid, "(RFC822)")
#                     raw_email = raw[0][1]
#                     msg = email.message_from_bytes(raw_email)

#                     record = {
#                         "uid": uid.decode(),
#                         "message_id": _message_id(msg, uid.decode()),
#                         "subject": _header(msg, "Subject"),
#                         "sender": _header(msg, "From"),
#                         "timestamp": _header(msg, "Date") or datetime.now(timezone.utc).isoformat(),
#                         "body": _body(msg)[:4000],   # cap at 4k chars for LLM
#                     }
#                     results.append(record)
#                 except Exception as exc:
#                     app_logger.error("Failed to parse UID %s: %s", uid, exc)

#             conn.logout()
#         except Exception as exc:
#             app_logger.error("IMAP connection failed: %s", exc)

#         app_logger.info("Fetched %d unread emails", len(results))
#         return results

#     def mark_as_read(self, uid: str, mailbox: str = "INBOX") -> None:
#         try:
#             conn = self._connect()
#             conn.select(mailbox)
#             conn.uid("store", uid, "+FLAGS", "\\Seen")
#             conn.logout()
#         except Exception as exc:
#             app_logger.error("Could not mark UID %s as read: %s", uid, exc)


# email_service = IMAPEmailService()





import email
import hashlib
import imaplib
import json
import re
from datetime import datetime, timezone
from email.header import decode_header, make_header
from pathlib import Path
from app.config import settings
from app.utils.logger import app_logger

# ── UID persistence path ─────────────────────────────────────────────────────
UID_STORE_PATH = Path("last_uid.json")


# ── Helper functions ─────────────────────────────────────────────────────────

def _load_last_uid() -> int:
    """Load the last processed UID from disk. Returns 0 if not found."""
    try:
        if UID_STORE_PATH.exists():
            return json.loads(UID_STORE_PATH.read_text()).get("last_uid", 0)
    except Exception:
        pass
    return 0


def _save_last_uid(uid: int) -> None:
    """Persist the last processed UID to disk."""
    try:
        UID_STORE_PATH.write_text(json.dumps({"last_uid": uid}))
    except Exception as exc:
        app_logger.error("Failed to persist last_uid: %s", exc)


def _decode_str(raw: bytes | str | None) -> str:
    """Safely decode bytes to str; pass-through for str; empty string for None."""
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


def _header(msg: email.message.Message, key: str) -> str:
    """Decode a potentially encoded email header (e.g. =?UTF-8?...?=)."""
    raw = msg.get(key, "")
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def _body(msg: email.message.Message) -> str:
    """
    Extract plain-text body from an email.
    - For multipart: walks parts and collects text/plain (skips attachments).
    - For single-part HTML: strips tags.
    """
    parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            cd = str(part.get("Content-Disposition", ""))
            if ct == "text/plain" and "attachment" not in cd:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    parts.append(payload.decode(charset, errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        charset = msg.get_content_charset() or "utf-8"
        raw_text = payload.decode(charset, errors="replace") if payload else ""
        if msg.get_content_type() == "text/html":
            raw_text = re.sub(r"<[^>]+>", " ", raw_text)
        parts.append(raw_text)

    return "\n".join(parts).strip()


def _message_id(msg: email.message.Message, uid: str) -> str:
    """Return a stable 16-char dedup key derived from Message-ID header."""
    mid = msg.get("Message-ID", uid)
    return hashlib.sha256(mid.encode()).hexdigest()[:16]


# ── Main service ─────────────────────────────────────────────────────────────

class IMAPEmailService:
    """
    Production-ready IMAP client:
    - Fetches UNSEEN (unread) emails only
    - Uses UID tracking persisted to disk to avoid reprocessing on restart
    - Works with Gmail INBOX (UNSEEN is unreliable on [Gmail]/All Mail)
    """

    def __init__(self) -> None:
        self.server = settings.imap_server
        self.port = settings.imap_port
        self.user = settings.email_address
        self.password = settings.email_password

        # Load persisted UID so restarts don't re-fetch old emails
        self.last_uid: int = _load_last_uid()

    def _connect(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(self.server, self.port)
        conn.login(self.user, self.password)
        return conn

    def _select_mailbox(self, conn, mailbox: str | None = None) -> None:
        # Use INBOX — [Gmail]/All Mail ignores \Seen flag in many Gmail configs
        mailbox = mailbox or "INBOX"
        status, _ = conn.select(mailbox)
        if status != "OK":
            raise Exception(f"Failed to select mailbox: {mailbox}")
        app_logger.info("Using mailbox: %s", mailbox)

    def fetch_new(self, limit: int = 10) -> list[dict]:
        """
        Fetch up to `limit` UNREAD emails newer than last_uid.
        Combines UNSEEN flag + UID range for accuracy.
        """
        if not self.user or not self.password:
            app_logger.warning("Email credentials not configured")
            return []

        results: list[dict] = []

        try:
            conn = self._connect()
            self._select_mailbox(conn)

            # When last_uid is known, narrow search to only newer UIDs
            if self.last_uid > 0:
                search_criteria = f"(UNSEEN UID {self.last_uid + 1}:*)"
            else:
                search_criteria = "(UNSEEN)"

            status, uid_data = conn.uid("search", None, search_criteria)

            if status != "OK":
                app_logger.error("UID search failed")
                conn.logout()
                return []

            uids = uid_data[0].split() if uid_data[0] else []

            if not uids:
                app_logger.info("No new unread emails found")
                conn.logout()
                return []

            # Newest first, capped at limit
            uids = sorted(uids, key=lambda x: int(x), reverse=True)[:limit]
            app_logger.info("Unread UIDs to process: %s", [u.decode() for u in uids])

            max_uid_seen = self.last_uid

            for uid in uids:
                try:
                    uid_int = int(uid)
                    status, raw = conn.uid("fetch", uid, "(RFC822 INTERNALDATE)")

                    if status != "OK" or not raw or not raw[0]:
                        continue

                    raw_email = raw[0][1]
                    meta = raw[0][0]

                    msg = email.message_from_bytes(raw_email)

                    subject       = _header(msg, "Subject")
                    sender        = _header(msg, "From")
                    date_hdr      = _header(msg, "Date")

                    match = re.search(rb'INTERNALDATE "([^"]+)"', meta)
                    internal_date = match.group(1).decode() if match else "N/A"

                    app_logger.info(
                        "UID=%s | INTERNALDATE=%s | SUBJECT=%s",
                        uid.decode(), internal_date, subject,
                    )

                    results.append({
                        "uid":           uid.decode(),
                        "message_id":    _message_id(msg, uid.decode()),
                        "subject":       subject,
                        "sender":        sender,
                        "timestamp":     date_hdr or datetime.now(timezone.utc).isoformat(),
                        "internal_date": internal_date,
                        "body":          _body(msg)[:4000],
                    })

                    if uid_int > max_uid_seen:
                        max_uid_seen = uid_int

                except Exception as exc:
                    app_logger.error("Failed to process UID %s: %s", uid, exc)

            # Persist only if we actually advanced
            if max_uid_seen > self.last_uid:
                self.last_uid = max_uid_seen
                _save_last_uid(self.last_uid)
                app_logger.info("Persisted last_uid → %s", self.last_uid)

            conn.logout()

        except Exception as exc:
            app_logger.error("IMAP failure: %s", exc)

        app_logger.info("Fetched %d new unread emails", len(results))
        return results

    def fetch_latest_debug(self, limit: int = 10) -> list[dict]:
        """Debug only — fetches latest emails regardless of read state or UID tracking."""
        results: list[dict] = []
        try:
            conn = self._connect()
            self._select_mailbox(conn)

            status, uid_data = conn.uid("search", None, "ALL")
            if status != "OK":
                return []

            uids = uid_data[0].split() if uid_data[0] else []
            uids = sorted(uids, key=lambda x: int(x), reverse=True)[:limit]
            app_logger.info("DEBUG latest UIDs: %s", [u.decode() for u in uids])

            for uid in uids:
                status, raw = conn.uid("fetch", uid, "(RFC822)")
                if status != "OK" or not raw or not raw[0]:
                    continue

                msg = email.message_from_bytes(raw[0][1])
                subject = _header(msg, "Subject")
                app_logger.info("DEBUG UID=%s SUBJECT=%s", uid.decode(), subject)
                results.append({"uid": uid.decode(), "subject": subject})

            conn.logout()
        except Exception as exc:
            app_logger.error("DEBUG fetch failed: %s", exc)

        return results

    def reset_uid_tracking(self) -> None:
        """Wipe UID tracking — next fetch_new() will reprocess all unread emails."""
        self.last_uid = 0
        _save_last_uid(0)
        app_logger.info("UID tracking reset to 0")

    def mark_as_read(self, uid: str) -> None:
        """Mark a single email UID as read (sets \\Seen flag on the server)."""
        try:
            conn = self._connect()
            self._select_mailbox(conn)

            status, _ = conn.uid("store", uid.encode(), "+FLAGS", "\\Seen")

            if status == "OK":
                app_logger.info("Marked UID=%s as read", uid)
            else:
                app_logger.warning("Failed to mark UID=%s as read", uid)

            conn.logout()

        except Exception as exc:
            app_logger.error("mark_as_read failed for UID=%s: %s", uid, exc)    


email_service = IMAPEmailService()