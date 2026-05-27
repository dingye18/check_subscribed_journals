"""ACS publications alert parser."""

from .heuristic import HeuristicParser, url_or_doi


def make_parser() -> HeuristicParser:
    return HeuristicParser(
        name="acs",
        url_pattern=url_or_doi("pubs.acs.org", "acs.org"),
        journal_default=None,
    )
