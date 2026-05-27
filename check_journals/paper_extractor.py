"""Orchestrate per-sender parsing with LLM fallback."""

from __future__ import annotations

import logging
from email.message import EmailMessage

from .config import SenderRule, SendersConfig
from .parsers import Paper, Parser

logger = logging.getLogger(__name__)


def extract_papers(
    msg: EmailMessage,
    rule: SenderRule,
    senders_cfg: SendersConfig,
    registry: dict[str, Parser],
) -> list[Paper]:
    """Run the registered parser for `rule`; on empty/failure use the fallback."""
    subject = str(msg.get("Subject", ""))
    sender = str(msg.get("From", ""))

    parser_key = rule.parser or senders_cfg.fallback_parser
    parser = registry.get(parser_key)
    papers: list[Paper] = []

    if parser is not None:
        try:
            papers = parser.parse(msg)
        except Exception as e:  # noqa: BLE001
            logger.warning("Parser %r failed for %r: %s", parser_key, sender, e)
            papers = []
    else:
        logger.warning("Unknown parser key %r; using fallback", parser_key)

    if not papers and parser_key != senders_cfg.fallback_parser:
        fallback = registry.get(senders_cfg.fallback_parser)
        if fallback is not None:
            try:
                papers = fallback.parse(msg)
            except Exception as e:  # noqa: BLE001
                logger.warning("Fallback parser failed: %s", e)
                papers = []

    # Annotate + dedupe.
    seen: set[str] = set()
    out: list[Paper] = []
    for p in papers:
        p.source_subject = subject
        p.source_sender = sender
        key = p.dedup_key()
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out
