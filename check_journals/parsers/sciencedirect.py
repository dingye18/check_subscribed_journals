"""ScienceDirect / Elsevier alerts parser."""

from .heuristic import HeuristicParser, url_or_doi


def make_parser() -> HeuristicParser:
    return HeuristicParser(
        name="sciencedirect",
        url_pattern=url_or_doi("sciencedirect.com", "elsevier.com"),
        journal_default=None,
    )
