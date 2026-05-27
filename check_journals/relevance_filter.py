"""LLM-based relevance classifier."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from .config import InterestsConfig, LLMConfig
from .llm_client import LLMClient
from .parsers import Paper

logger = logging.getLogger(__name__)


@dataclass
class Verdict:
    match: bool
    score: float
    reason: str
    matched_tags: list[str]


_SYSTEM_PROMPT = (
    "You are an academic relevance classifier. Given a researcher's interest "
    "tags and short description, plus a paper's metadata, decide whether the "
    "paper is likely relevant to that researcher. Respond with STRICT JSON only, "
    "no prose, no markdown. "
    'Schema: {"match": bool, "score": number 0..1, "reason": str (<= 30 words), '
    '"matched_tags": [str]}. '
    "Be strict — only set match=true when score >= the threshold provided."
)


class RelevanceFilter:
    def __init__(self, llm: LLMClient, llm_cfg: LLMConfig, interests: InterestsConfig) -> None:
        self._llm = llm
        self._cfg = llm_cfg
        self._interests = interests
        self._cache: dict[str, Verdict] = {}

    def judge(self, paper: Paper) -> Verdict:
        key = paper.dedup_key()
        if key in self._cache:
            return self._cache[key]

        user = (
            f"INTEREST_TAGS: {self._interests.tags}\n"
            f"INTEREST_DESCRIPTION: {self._interests.description}\n"
            f"SCORE_THRESHOLD: {self._cfg.score_threshold}\n\n"
            "PAPER:\n"
            f"  title: {paper.title}\n"
            f"  authors: {', '.join(paper.authors) if paper.authors else 'unknown'}\n"
            f"  journal: {paper.journal or 'unknown'}\n"
            f"  doi: {paper.doi or 'unknown'}\n"
            f"  url: {paper.url or 'unknown'}\n"
            f"  snippet: {paper.snippet or ''}\n"
        )

        try:
            data = self._llm.chat_json(_SYSTEM_PROMPT, user, max_tokens=300)
        except Exception as e:  # noqa: BLE001
            logger.warning("Relevance LLM call failed for %r: %s", paper.title[:80], e)
            v = Verdict(match=False, score=0.0, reason=f"LLM error: {e}", matched_tags=[])
            self._cache[key] = v
            return v

        try:
            score = float(data.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        score = max(0.0, min(1.0, score))
        match = bool(data.get("match", False)) and score >= self._cfg.score_threshold
        reason = str(data.get("reason", "") or "").strip()
        matched_tags = data.get("matched_tags") or []
        if not isinstance(matched_tags, list):
            matched_tags = []
        matched_tags = [str(t) for t in matched_tags]

        v = Verdict(match=match, score=score, reason=reason, matched_tags=matched_tags)
        self._cache[key] = v
        return v
