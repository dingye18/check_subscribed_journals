"""Nature alerts parser."""

from .heuristic import HeuristicParser, url_or_doi


def make_parser() -> HeuristicParser:
    return HeuristicParser(
        name="nature",
        url_pattern=url_or_doi("nature.com"),
        journal_default=None,
    )
