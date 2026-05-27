"""Configuration models and loader.

Loads YAML config and overlays secrets from environment variables (`.env` is loaded
by the CLI before this module is invoked). Validation is done with pydantic so
errors surface early with clear messages.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator


class ImapConfig(BaseModel):
    host: str = "imap.mail.me.com"
    port: int = 993
    username: str
    mailbox: str = "INBOX"
    since_days: int = Field(default=7, ge=1, le=365)
    # Secret loaded from env, not YAML.
    password: str = Field(default="", repr=False)


class SenderRule(BaseModel):
    match: str
    parser: str | None = None


class SendersConfig(BaseModel):
    allowlist: list[SenderRule]
    fallback_parser: str = "generic_llm"


class InterestsConfig(BaseModel):
    tags: list[str]
    description: str = ""

    @field_validator("tags")
    @classmethod
    def _non_empty_tags(cls, v: list[str]) -> list[str]:
        v = [t.strip() for t in v if t and t.strip()]
        if not v:
            raise ValueError("interests.tags must contain at least one non-empty tag")
        return v


class LLMConfig(BaseModel):
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    temperature: float = 0.0
    request_timeout_s: float = 60.0
    max_retries: int = 3
    score_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    # Secret loaded from env.
    api_key: str = Field(default="", repr=False)


class OutputConfig(BaseModel):
    group_by: Literal["journal", "tag", "none"] = "journal"
    include_unmatched_summary: bool = True


class AppConfig(BaseModel):
    imap: ImapConfig
    senders: SendersConfig
    interests: InterestsConfig
    llm: LLMConfig
    output: OutputConfig = OutputConfig()


def load_config(path: str | Path) -> AppConfig:
    """Load YAML config from `path` and overlay secrets/overrides from env vars."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Config file not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    # Env overlays (secrets + optional overrides).
    raw.setdefault("imap", {})
    raw.setdefault("llm", {})

    icloud_pw = os.environ.get("ICLOUD_APP_PASSWORD", "")
    if icloud_pw:
        raw["imap"]["password"] = icloud_pw

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        raw["llm"]["api_key"] = api_key

    if base_url := os.environ.get("OPENAI_BASE_URL"):
        raw["llm"]["base_url"] = base_url
    if model := os.environ.get("OPENAI_MODEL"):
        raw["llm"]["model"] = model

    cfg = AppConfig.model_validate(raw)

    if not cfg.imap.password:
        raise ValueError(
            "ICLOUD_APP_PASSWORD env var is required (set it in .env or your shell)."
        )
    if not cfg.llm.api_key:
        raise ValueError(
            "OPENAI_API_KEY env var is required (set it in .env or your shell)."
        )
    return cfg
