"""Thin OpenAI-compatible client wrapper.

Returns parsed JSON dicts using `response_format={"type": "json_object"}` and
applies exponential-backoff retries.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from openai import OpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .config import LLMConfig

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, cfg: LLMConfig) -> None:
        self._cfg = cfg
        self._client = OpenAI(
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            timeout=cfg.request_timeout_s,
        )

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Call chat.completions and return the parsed JSON object."""

        @retry(
            reraise=True,
            stop=stop_after_attempt(self._cfg.max_retries),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type(Exception),
        )
        def _call() -> dict[str, Any]:
            try:
                resp = self._client.chat.completions.create(
                    model=self._cfg.model,
                    temperature=self._cfg.temperature,
                    response_format={"type": "json_object"},
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("LLM request failed: %s", e)
                raise

            content = resp.choices[0].message.content or "{}"
            try:
                return json.loads(content)
            except json.JSONDecodeError as e:
                logger.warning("LLM returned non-JSON content; retrying. err=%s", e)
                raise LLMError(f"Invalid JSON from LLM: {e}") from e

        return _call()
