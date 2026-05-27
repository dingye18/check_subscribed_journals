"""Common parser interfaces and helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

from bs4 import BeautifulSoup

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)


@dataclass
class Paper:
    title: str
    authors: list[str] = field(default_factory=list)
    journal: str | None = None
    doi: str | None = None
    url: str | None = None
    snippet: str | None = None
    source_subject: str = ""
    source_sender: str = ""

    def dedup_key(self) -> str:
        if self.doi:
            return f"doi:{self.doi.lower()}"
        if self.url:
            return f"url:{self.url.lower()}"
        return f"title:{(self.title or '').strip().lower()}"


class Parser(Protocol):
    def parse(self, msg: EmailMessage) -> list[Paper]: ...


# ---------- helpers ----------

def extract_html(msg: EmailMessage) -> str:
    """Return the best HTML body or empty string."""
    body = msg.get_body(preferencelist=("html",))
    if body is None:
        return ""
    try:
        return body.get_content() or ""
    except Exception:  # noqa: BLE001
        payload = body.get_payload(decode=True) or b""
        return payload.decode(body.get_content_charset() or "utf-8", errors="replace")


def extract_text(msg: EmailMessage) -> str:
    """Return the best plain-text body, falling back to stripped HTML."""
    body = msg.get_body(preferencelist=("plain",))
    if body is not None:
        try:
            return body.get_content() or ""
        except Exception:  # noqa: BLE001
            payload = body.get_payload(decode=True) or b""
            return payload.decode(body.get_content_charset() or "utf-8", errors="replace")
    html = extract_html(msg)
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    return soup.get_text(separator="\n")


def html_to_soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "lxml")


def find_doi(text: str) -> str | None:
    if not text:
        return None
    m = DOI_RE.search(text)
    if not m:
        return None
    doi = m.group(0).rstrip(").,;:]\"'")
    return doi
