"""Springer / SpringerLink alerts parser."""

from .heuristic import HeuristicParser, url_or_doi


def make_parser() -> HeuristicParser:
    return HeuristicParser(
        name="springer",
        url_pattern=url_or_doi("link.springer.com", "springer.com"),
        journal_default=None,
    )
