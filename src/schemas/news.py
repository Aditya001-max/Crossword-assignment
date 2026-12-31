"""News domain Pydantic contracts."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Topic = Literal["sports", "entertainment", "current_affairs", "other"]
VALID_TOPICS: tuple[Topic, ...] = ("sports", "entertainment", "current_affairs", "other")


class NewsArticle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_id: str = Field(min_length=1)
    topic: Topic
    title: str = Field(min_length=1)
    url: str = Field(min_length=8)
    published_date: str  # YYYY-MM-DD
    section: str = ""
    body_text: str = ""
    source_provider: str = "guardian_api"

    @field_validator("url")
    @classmethod
    def check_http_url(cls, v: str) -> str:
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("Article URL must start with http:// or https://")
        return v

    @field_validator("published_date")
    @classmethod
    def check_iso_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v


class NewsCorpus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    news_date: str
    fetched_at: str
    timezone_convention: str = "UTC"
    source_provider: str = "guardian_api"
    sha256: str = ""
    articles: list[NewsArticle] = Field(default_factory=list)

    @field_validator("news_date")
    @classmethod
    def check_iso_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v


class NewsEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_id: str
    title: str
    url: str
    published_date: str
    evidence_quote: str
    headline_contains_answer: bool
