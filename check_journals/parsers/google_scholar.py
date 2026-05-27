"""Google Scholar alerts parser.

Scholar emails use <h3> for the article title with an <a> wrapping it. The
default heuristic parser already handles this layout well; we just give it a
broad URL pattern so any link is considered.
"""

from __future__ import annotations

import logging
from email.message import EmailMessage

from .base import Paper, extract_html, find_doi, html_to_soup

logger = logging.getLogger(__name__)


class GoogleScholarParser:
    name = "google_scholar"

    def parse(self, msg: EmailMessage) -> list[Paper]:
        html = extract_html(msg)
        if not html:
            return []
        soup = html_to_soup(html)
        out: list[Paper] = []
        seen: set[str] = set()
        for h3 in soup.find_all("h3"):
            a = h3.find("a", href=True)
            if a is None:
                continue
            title = a.get_text(strip=True)
            if not title:
                continue
            url = a["href"]
            # Authors / journal often appear in the next sibling div with green text.
            authors: list[str] = []
            journal: str | None = None
            snippet: str | None = None
            sib = h3.find_next_sibling()
            if sib is not None:
                meta_text = sib.get_text(" ", strip=True)
                if meta_text:
                    # Pattern usually: "Author A, Author B - Journal X, Year - publisher"
                    parts = [p.strip() for p in meta_text.split(" - ")]
                    if parts:
                        if "," in parts[0]:
                            authors = [s.strip() for s in parts[0].split(",") if s.strip()]
                        if len(parts) >= 2:
                            journal = parts[1]
                # The next sibling after that is usually the snippet.
                next_sib = sib.find_next_sibling()
                if next_sib is not None:
                    snippet = next_sib.get_text(" ", strip=True)[:400] or None

            paper = Paper(
                title=title,
                authors=authors,
                journal=journal,
                doi=find_doi(url) or find_doi(title),
                url=url,
                snippet=snippet,
            )
            key = paper.dedup_key()
            if key in seen:
                continue
            seen.add(key)
            out.append(paper)
        return out


def make_parser() -> GoogleScholarParser:
    return GoogleScholarParser()
