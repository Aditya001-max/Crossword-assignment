"""Crossword puzzle contracts (strict separation of PrivatePuzzle vs PublicPuzzle vs SubmissionPuzzle)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.schemas.news import NewsEvidence, Topic

Direction = Literal["across", "down"]
GRID_SIZE = 9
WORD_COUNT = 8


class WordSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str
    published_date: str


class WordCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    topic: Topic
    evidence: NewsEvidence
    clue_draft: str
    headline_visible: bool
    familiarity_est: float = Field(ge=0.0, le=1.0, default=0.6)
    difficulty_est: float = Field(ge=0.0, le=1.0, default=0.5)
    news_specificity: float = Field(ge=0.0, le=1.0, default=0.7)
    intersection_score: float = Field(ge=0.0, default=0.0)
    composite_score: float = 0.0

    @field_validator("answer")
    @classmethod
    def normalize_and_validate_answer(cls, v: str) -> str:
        ans = v.strip().upper()
        if not re.fullmatch(r"[A-Z]{3,9}", ans):
            raise ValueError(f"Answer must be 3-9 uppercase A-Z letters, got {v!r}")
        return ans


class CrosswordWord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    direction: Direction
    row: int = Field(ge=1, le=GRID_SIZE)
    col: int = Field(ge=1, le=GRID_SIZE)
    answer: str
    clue: str
    topic: Topic
    source: WordSource


class CrosswordGrid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[str]
    crossings_count: int = Field(ge=0)
    connected: bool

    @field_validator("rows")
    @classmethod
    def check_grid_dims(cls, rows: list[str]) -> list[str]:
        if len(rows) != GRID_SIZE or any(
            len(r) != GRID_SIZE or not re.fullmatch(r"[A-Z#]+", r) for r in rows
        ):
            raise ValueError("Grid must be 9 strings of 9 chars matching [A-Z#]+")
        return rows


class CraftMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    avg_clue_words: float
    min_clue_words: int
    max_clue_words: int
    crossings_count: int
    topic_counts: dict[str, int]
    unique_sources: int
    headline_visible_count: int
    answer_length_avg: float
    news_specificity_avg: float = 0.7
    generic_clue_warnings: list[str] = Field(default_factory=list)
    generic_answer_warnings: list[str] = Field(default_factory=list)


class PrivatePuzzle(BaseModel):
    """TRUSTED ZONE ONLY — contains answers and source evidence. Never pass to Player."""

    model_config = ConfigDict(extra="forbid")

    puzzle_id: str
    news_date: str
    grid: CrosswordGrid
    words: list[CrosswordWord]
    evidences: list[NewsEvidence]
    creator_version: int
    craft_metrics: CraftMetrics


class PublicClue(BaseModel):
    """PLAYER-SAFE clue DTO — structurally omits answer and private evidence."""

    model_config = ConfigDict(extra="forbid")

    id: str
    direction: Direction
    row: int = Field(ge=1, le=GRID_SIZE)
    col: int = Field(ge=1, le=GRID_SIZE)
    length: int = Field(ge=3, le=GRID_SIZE)
    clue: str
    topic: Topic
    pattern_mask: str  # e.g. "_ _ A _ _" (only revealed crossings, '_' for unknown)
    revealed_crossings: int = Field(ge=0)


class PublicPuzzle(BaseModel):
    """PLAYER-SAFE board DTO — structurally omits all unrevealed letters and answers."""

    model_config = ConfigDict(extra="forbid")

    puzzle_id: str
    news_date: str
    empty_grid_mask: list[str]  # '#' empty, '_' unrevealed letter, A-Z only if player solved crossing
    clues: list[PublicClue]


class SubmissionAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word: str
    guess: str


class SubmissionPlay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: str
    attempts: list[SubmissionAttempt]
    gave_up: bool
    words_solved: int


class SubmissionPuzzle(BaseModel):
    """Exact official schema matching sample_puzzle.json and check_puzzle.py (extra='forbid')."""

    model_config = ConfigDict(extra="forbid")

    puzzle_id: str
    news_date: str
    grid: list[str]
    words: list[CrosswordWord]
    plays: list[SubmissionPlay]
