"""Heuristic parser usable across many publishers.

Strategy: find anchor tags whose href matches a per-publisher domain pattern
(or a DOI), then derive title/authors from the surrounding HTML. Designed to
return zero results gracefully when the layout doesn't match — the orchestrator
will then fall through to the LLM-based extractor.
"""

from __future__ import annotations

import logging
import re
from email.message import EmailMessage
from urllib.parse import urlparse

from .base import (
    Paper,
    extract_html,
    find_doi,
    html_to_soup,
)

logger = logging.getLogger(__name__)


class HeuristicParser:
    """A best-effort HTML scraper keyed off a publisher URL pattern."""

    def __init__(
        self,
        name: str,
        url_pattern: re.Pattern[str],
        journal_default: str | None = None,
    ) -> None:
        self.name = name
        self.url_pattern = url_pattern
        self.journal_default = journal_default

    def parse(self, msg: EmailMessage) -> list[Paper]:
        html = extract_html(msg)
        if not html:
            return []
        try:
            soup = html_to_soup(html)
        except Exception as e:  # noqa: BLE001
            logger.debug("[%s] soup failed: %s", self.name, e)
            return []

        seen_keys: set[str] = set()
        out: list[Paper] = []

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or not self.url_pattern.search(href):
                continue
            title = (a.get_text() or "").strip()
            if len(title) < 10:
                # Likely a "read more" / "view article" link, not the title itself.
                continue
            if any(skip in title.lower() for skip in ("unsubscribe", "view in browser",
                                                       "manage preferences", "read more")):
                continue

            doi = find_doi(href) or find_doi(title)
            url = href
            # Authors / snippet best-effort: look at the next text-bearing sibling.
            snippet = None
            authors: list[str] = []
            parent = a.parent
            if parent is not None:
                # Pull a chunk of nearby text excluding the link itself.
                ctx = parent.get_text(" ", strip=True)
                if ctx and ctx != title:
                    # Trim the title from the context.
                    ctx_minus = ctx.replace(title, "", 1).strip(" -—|·,")
                    if ctx_minus:
                        snippet = ctx_minus[:400]
                        # Naive author detection: comma-separated short tokens before the snippet.
                        first_chunk = ctx_minus.split(".")[0]
                        if 2 <= first_chunk.count(",") <= 12 and len(first_chunk) < 300:
                            authors = [s.strip() for s in first_chunk.split(",") if s.strip()]

            paper = Paper(
                title=title,
                authors=authors,
                journal=self.journal_default,
                doi=doi,
                url=url,
                snippet=snippet,
            )
            key = paper.dedup_key()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            out.append(paper)

        # If we got something nonsensical (lots of footer links), guard with cap.
        if len(out) > 100:
            logger.debug("[%s] too many candidates (%d); discarding heuristic result",
                         self.name, len(out))
            return []
        return out


def doi_url_pattern() -> re.Pattern[str]:
    return re.compile(r"(doi\.org/10\.|/doi/(abs|full|pdf)?/?10\.)", re.IGNORECASE)


def domain_pattern(*domains: str) -> re.Pattern[str]:
    parts = "|".join(re.escape(d) for d in domains)
    return re.compile(rf"://([^/]+\.)?({parts})(/|$)", re.IGNORECASE)


def url_or_doi(*domains: str) -> re.Pattern[str]:
    parts = "|".join(re.escape(d) for d in domains)
    return re.compile(
        rf"(://([^/]+\.)?({parts})(/|$)|doi\.org/10\.|/doi/(abs|full|pdf)?/?10\.)",
        re.IGNORECASE,
    )


# Avoid unused-import warning for urlparse if we trim later.
_ = urlparse
