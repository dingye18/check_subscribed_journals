"""Wiley Online Library alerts parser."""

from .heuristic import HeuristicParser, url_or_doi


def make_parser() -> HeuristicParser:
    return HeuristicParser(
        name="wiley",
        url_pattern=url_or_doi("onlinelibrary.wiley.com", "wiley.com"),
        journal_default=None,
    )
