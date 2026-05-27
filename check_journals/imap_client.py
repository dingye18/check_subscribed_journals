"""Read-only iCloud IMAP client.

Uses `select(readonly=True)` AND `BODY.PEEK[]` so the `\\Seen` flag is never set
on the server.
"""

from __future__ import annotations

import email
import imaplib
import logging
from contextlib import AbstractContextManager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import default as default_policy
from typing import Iterator

from .config import ImapConfig, SenderRule

logger = logging.getLogger(__name__)


def _format_imap_date(d: datetime) -> str:
    # RFC 3501 internal-date: e.g. "19-May-2026"
    return d.strftime("%d-%b-%Y")


def _from_matches(from_header: str, rules: list[SenderRule]) -> SenderRule | None:
    h = (from_header or "").lower()
    for rule in rules:
        if rule.match.lower() in h:
            return rule
    return None


class ICloudIMAPClient(AbstractContextManager):
    def __init__(self, cfg: ImapConfig) -> None:
        self._cfg = cfg
        self._conn: imaplib.IMAP4_SSL | None = None

    # Context manager
    def __enter__(self) -> "ICloudIMAPClient":
        self._conn = imaplib.IMAP4_SSL(self._cfg.host, self._cfg.port)
        try:
            self._conn.login(self._cfg.username, self._cfg.password)
        except imaplib.IMAP4.error as e:
            raise RuntimeError(
                f"IMAP login failed for {self._cfg.username}: {e}. "
                "Check ICLOUD_APP_PASSWORD (must be an app-specific password)."
            ) from e
        # readonly=True ensures \Seen is not set when fetching messages.
        typ, _ = self._conn.select(self._cfg.mailbox, readonly=True)
        if typ != "OK":
            raise RuntimeError(f"Could not select mailbox {self._cfg.mailbox!r}")
        logger.info("Connected to %s as %s (mailbox=%s, readonly)",
                    self._cfg.host, self._cfg.username, self._cfg.mailbox)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._conn is None:
            return
        try:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn.logout()
        finally:
            self._conn = None

    # ----- search / fetch -----
    def search_unread(self, since_days: int) -> list[bytes]:
        assert self._conn is not None
        since = datetime.now(timezone.utc) - timedelta(days=since_days)
        criteria = f'(UNSEEN SINCE "{_format_imap_date(since)}")'
        typ, data = self._conn.search(None, criteria)
        if typ != "OK":
            raise RuntimeError(f"IMAP search failed: {data!r}")
        ids = data[0].split() if data and data[0] else []
        logger.info("Found %d unread messages since %s", len(ids), _format_imap_date(since))
        return ids

    def fetch(self, msg_id: bytes) -> EmailMessage:
        assert self._conn is not None
        # BODY.PEEK[] retrieves the full message without setting \Seen.
        typ, data = self._conn.fetch(msg_id, "(BODY.PEEK[])")
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            raise RuntimeError(f"IMAP fetch failed for {msg_id!r}: {data!r}")
        raw_bytes = data[0][1]
        return email.message_from_bytes(raw_bytes, policy=default_policy)  # type: ignore[return-value]

    def iter_matching(
        self,
        rules: list[SenderRule],
        since_days: int | None = None,
        limit: int | None = None,
    ) -> Iterator[tuple[EmailMessage, SenderRule]]:
        """Yield (message, matching_rule) for unread emails whose `From` matches any rule."""
        days = since_days if since_days is not None else self._cfg.since_days
        ids = self.search_unread(days)
        yielded = 0
        for mid in ids:
            try:
                msg = self.fetch(mid)
            except Exception as e:  # noqa: BLE001
                logger.warning("Skipping message %s: fetch failed: %s", mid, e)
                continue
            from_hdr = str(msg.get("From", ""))
            rule = _from_matches(from_hdr, rules)
            if rule is None:
                continue
            yield msg, rule
            yielded += 1
            if limit is not None and yielded >= limit:
                break
