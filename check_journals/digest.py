"""Markdown digest renderer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable

from .config import OutputConfig
from .parsers import Paper
from .relevance_filter import Verdict


@dataclass
class JudgedPaper:
    paper: Paper
    verdict: Verdict


def _fmt_paper(jp: JudgedPaper) -> str:
    p = jp.paper
    v = jp.verdict
    authors = ", ".join(p.authors) if p.authors else "_authors n/a_"
    bullets = [f"- **{p.title}** — {authors}"]
    locator_parts = []
    if p.doi:
        locator_parts.append(f"DOI: `{p.doi}`")
    if p.url:
        locator_parts.append(f"[link]({p.url})")
    if locator_parts:
        bullets.append("    - " + " | ".join(locator_parts))
    tags = ", ".join(v.matched_tags) if v.matched_tags else "—"
    bullets.append(
        f"    - Why: {v.reason or '_no reason given_'} "
        f"(score {v.score:.2f}, tags: {tags})"
    )
    return "\n".join(bullets)


def render(
    judged: Iterable[JudgedPaper],
    *,
    output_cfg: OutputConfig,
    scanned_emails: int,
    extracted: int,
) -> str:
    judged = list(judged)
    matched = [j for j in judged if j.verdict.match]
    unmatched = [j for j in judged if not j.verdict.match]

    lines: list[str] = []
    lines.append(f"# Journal Digest — {date.today().isoformat()}")
    lines.append("")
    lines.append(
        f"_Scanned **{scanned_emails}** matching email(s); extracted "
        f"**{extracted}** paper(s); **{len(matched)}** matched your interests._"
    )
    lines.append("")

    if not matched:
        lines.append("> No papers matched your interest tags this run.")
        lines.append("")
    else:
        groups: dict[str, list[JudgedPaper]] = defaultdict(list)
        if output_cfg.group_by == "journal":
            for jp in matched:
                groups[jp.paper.journal or "Other"].append(jp)
        elif output_cfg.group_by == "tag":
            for jp in matched:
                if jp.verdict.matched_tags:
                    for t in jp.verdict.matched_tags:
                        groups[t].append(jp)
                else:
                    groups["Other"].append(jp)
        else:
            groups["Matched papers"] = list(matched)

        for heading in sorted(groups):
            items = sorted(
                groups[heading], key=lambda j: j.verdict.score, reverse=True
            )
            lines.append(f"## {heading}")
            lines.append("")
            for jp in items:
                lines.append(_fmt_paper(jp))
            lines.append("")

    if output_cfg.include_unmatched_summary and unmatched:
        lines.append("---")
        lines.append("")
        lines.append("<details>")
        lines.append(f"<summary>Skipped ({len(unmatched)} unmatched paper(s))</summary>")
        lines.append("")
        for jp in sorted(unmatched, key=lambda j: j.verdict.score, reverse=True):
            authors = ", ".join(jp.paper.authors) if jp.paper.authors else "_authors n/a_"
            extra = f" — {jp.verdict.reason}" if jp.verdict.reason else ""
            lines.append(
                f"- {jp.paper.title} — {authors} (score {jp.verdict.score:.2f}){extra}"
            )
        lines.append("")
        lines.append("</details>")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
