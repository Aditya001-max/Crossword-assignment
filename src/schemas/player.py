"""Player persona and gameplay contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.news import Topic

PersonaId = Literal["sports_fan", "entertainment_fan", "current_affairs_fan"]
PERSONA_LIMITS: dict[PersonaId, int] = {
    "sports_fan": 3,
    "entertainment_fan": 4,
    "current_affairs_fan": 6,
}


class PersonaConfiguration(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    persona_id: PersonaId
    display_name: str
    full_article_topics: list[Topic]
    miss_limit: int = Field(ge=1, le=8)
    description: str


class PersonaNewsItem(BaseModel):
    """Topic-gated article view. body_text MUST be None for non-preferred topics."""

    model_config = ConfigDict(extra="forbid")

    article_id: str
    topic: Topic
    title: str
    body_text: str | None = None


class PersonaNewsView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona_id: PersonaId
    news_date: str
    items: list[PersonaNewsItem]


class GuessAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word: str
    guess: str  # uppercase A-Z or ""
    is_correct: bool
    revealed_crossings_at_attempt: int = 0
    topic: Topic = "other"
    headline_visible: bool = False


class GameplayResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: PersonaId
    attempts: list[GuessAttempt]
    gave_up: bool
    words_solved: int = Field(ge=0, le=8)
    streak_at_end: int = Field(ge=0)
    persona_loss: int = Field(ge=0)
    premature_give_up: bool = False
