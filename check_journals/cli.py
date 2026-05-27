"""Command-line entry point."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from .config import load_config
from .digest import JudgedPaper, render
from .imap_client import ICloudIMAPClient
from .llm_client import LLMClient
from .paper_extractor import extract_papers
from .parsers import build_registry
from .relevance_filter import RelevanceFilter

logger = logging.getLogger("check_journals")


def _build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check-journals",
        description=(
            "Read unread iCloud emails, extract papers from journal alerts, and "
            "print a Markdown digest of papers matching your interest tags."
        ),
    )
    p.add_argument("--config", "-c", required=True, help="Path to YAML config file.")
    p.add_argument(
        "--env",
        default=".env",
        help="Path to .env file with secrets (default: ./.env).",
    )
    p.add_argument(
        "--since",
        type=int,
        default=None,
        help="Override imap.since_days from config.",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max number of matching emails to process (useful for smoke tests).",
    )
    p.add_argument(
        "--output",
        "-o",
        default=None,
        help="Also write the digest to this file (Markdown).",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip the LLM relevance step; emit every extracted paper as 'matched'.",
    )
    p.add_argument(
        "--verbose", "-v", action="store_true", help="Verbose logging to stderr."
    )
    return p


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    args = _build_argparser().parse_args(argv)
    _setup_logging(args.verbose)

    env_path = Path(args.env)
    if env_path.is_file():
        load_dotenv(env_path)

    try:
        cfg = load_config(args.config)
    except Exception as e:  # noqa: BLE001
        print(f"Configuration error: {e}", file=sys.stderr)
        return 2

    llm = LLMClient(cfg.llm)
    registry = build_registry(llm)
    relevance = RelevanceFilter(llm, cfg.llm, cfg.interests)

    judged: list[JudgedPaper] = []
    scanned = 0
    extracted_total = 0

    try:
        with ICloudIMAPClient(cfg.imap) as client:
            for msg, rule in client.iter_matching(
                cfg.senders.allowlist,
                since_days=args.since,
                limit=args.limit,
            ):
                scanned += 1
                papers = extract_papers(msg, rule, cfg.senders, registry)
                extracted_total += len(papers)
                logger.info(
                    "Email %r from %r -> %d paper(s)",
                    str(msg.get("Subject", ""))[:80],
                    str(msg.get("From", ""))[:80],
                    len(papers),
                )
                for p in papers:
                    if args.dry_run:
                        from .relevance_filter import Verdict

                        verdict = Verdict(
                            match=True,
                            score=1.0,
                            reason="dry-run",
                            matched_tags=[],
                        )
                    else:
                        verdict = relevance.judge(p)
                    judged.append(JudgedPaper(paper=p, verdict=verdict))
    except Exception as e:  # noqa: BLE001
        print(f"Error: {e}", file=sys.stderr)
        return 1

    md = render(
        judged,
        output_cfg=cfg.output,
        scanned_emails=scanned,
        extracted=extracted_total,
    )
    sys.stdout.write(md)
    if args.output:
        Path(args.output).write_text(md, encoding="utf-8")
        logger.info("Wrote digest to %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
