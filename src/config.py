"""Typed application configuration loaded from environment / .env."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSIGNMENT_DIR = PROJECT_ROOT / "crossword-assignment"
CHECK_PUZZLE_PATH = ASSIGNMENT_DIR / "check_puzzle.py"
CONFIG_DIR = PROJECT_ROOT / "config"
PROMPTS_DIR = PROJECT_ROOT / "prompts"
IS_VERCEL = bool(os.environ.get("VERCEL"))
RUNTIME_ROOT = Path("/tmp/crossword_studio") if IS_VERCEL else PROJECT_ROOT
DATA_NEWS_DIR = RUNTIME_ROOT / "data" / "news"
DATA_DAILY_DIR = RUNTIME_ROOT / "data" / "daily"
DAILY_HUMAN_STATS_PATH = RUNTIME_ROOT / "data" / "daily_human_stats.json"
STATE_DIR = PROJECT_ROOT / "state"
LOGS_DIR = RUNTIME_ROOT / "logs"
EXPERIMENTS_DIR = PROJECT_ROOT / "experiments"
SUBMISSION_DIR = PROJECT_ROOT / "submission"

LLMProvider = Literal["anthropic", "gemini", "openai", "mock"]


def redact_secret(text: str, secret: str) -> str:
    """Remove any occurrence of a secret token before surfacing error messages or logs."""
    if not text or not secret:
        return text
    return text.replace(secret, "[REDACTED]")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # News source
    guardian_api_key: str = Field(default="", alias="GUARDIAN_API_KEY")

    # LLM provider & keys
    llm_provider: LLMProvider = Field(default="gemini", alias="LLM_PROVIDER")
    llm_model: str = Field(default="gemini-2.5-flash", alias="LLM_MODEL")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")

    # Experiment controls
    creator_temperature: float = Field(default=0.25, ge=0.0, le=1.0, alias="CREATOR_TEMPERATURE")
    player_temperature: float = Field(default=0.0, ge=0.0, le=1.0, alias="PLAYER_TEMPERATURE")
    max_budget_usd: float = Field(default=5.0, ge=0.0, alias="MAX_BUDGET_USD")
    request_timeout_s: float = Field(default=45.0, gt=0.0, alias="REQUEST_TIMEOUT_S")
    timezone_convention: str = Field(default="UTC", alias="TIMEZONE_CONVENTION")
    random_seed: int = Field(default=42, alias="RANDOM_SEED")

    def require_llm_key(self) -> str:
        if self.llm_provider == "anthropic":
            return self.anthropic_api_key
        if self.llm_provider == "gemini":
            return self.gemini_api_key
        if self.llm_provider == "openai":
            return self.openai_api_key
        return "mock"
