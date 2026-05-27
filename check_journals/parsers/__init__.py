"""Per-sender parser registry.

The generic LLM parser is registered lazily because it requires a live
`LLMClient`. Use `build_registry(llm)` from the orchestrator to obtain a
fully-populated mapping.
"""

from __future__ import annotations

from ..llm_client import LLMClient
from .acs import make_parser as _acs
from .base import Paper, Parser  # re-export
from .generic_llm import GenericLLMParser
from .google_scholar import make_parser as _scholar
from .nature import make_parser as _nature
from .sciencedirect import make_parser as _sd
from .springer import make_parser as _springer
from .wiley import make_parser as _wiley

__all__ = ["Paper", "Parser", "build_registry"]


def build_registry(llm: LLMClient) -> dict[str, Parser]:
    return {
        "acs": _acs(),
        "nature": _nature(),
        "springer": _springer(),
        "wiley": _wiley(),
        "sciencedirect": _sd(),
        "google_scholar": _scholar(),
        "generic_llm": GenericLLMParser(llm),
    }
