"""LLM-assisted fallback parser.

Used when no per-sender parser is registered or when a per-sender parser fails
or returns zero papers.
"""

from __future__ import annotations

import logging
from email.message import EmailMessage

from ..llm_client import LLMClient
from .base import Paper, extract_text, find_doi

logger = logging.getLogger(__name__)

_MAX_CHARS = 12_000

_SYSTEM_PROMPT = (
    "You extract academic paper entries from a journal-alert newsletter email. "
    "Return STRICT JSON only — no prose, no markdown. "
    'Schema: {"papers": [{"title": str, "authors": [str], "journal": str|null, '
    '"doi": str|null, "url": str|null, "snippet": str|null}]}. '
    "If the email mentions no individual papers, return {\"papers\": []}."
)


class GenericLLMParser:
    """Parser that asks an LLM to extract paper entries."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    def parse(self, msg: EmailMessage) -> list[Paper]:
        text = extract_text(msg).strip()
        if not text:
            return []
        if len(text) > _MAX_CHARS:
            text = text[:_MAX_CHARS]

        subject = str(msg.get("Subject", ""))
        user_prompt = (
            f"Email subject: {subject}\n\n"
            f"Email body (plain text):\n{text}\n\n"
            "Extract individual academic papers as JSON per the schema."
        )

        try:
            data = self._llm.chat_json(_SYSTEM_PROMPT, user_prompt, max_tokens=2000)
        except Exception as e:  # noqa: BLE001
            logger.warning("Generic LLM parser failed: %s", e)
            return []

        raw_papers = data.get("papers") or []
        out: list[Paper] = []
        for p in raw_papers:
            if not isinstance(p, dict):
                continue
            title = (p.get("title") or "").strip()
            if not title:
                continue
            authors = p.get("authors") or []
            if not isinstance(authors, list):
                authors = []
            doi = p.get("doi") or find_doi(p.get("url") or "") or find_doi(title)
            out.append(
                Paper(
                    title=title,
                    authors=[str(a) for a in authors],
                    journal=(p.get("journal") or None),
                    doi=doi or None,
                    url=(p.get("url") or None),
                    snippet=(p.get("snippet") or None),
                )
            )
        return out
