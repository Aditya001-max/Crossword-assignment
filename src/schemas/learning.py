"""Creator learning state, updates, round results, and evaluation schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.player import GameplayResult
from src.schemas.puzzle import CraftMetrics


class LLMUsageStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    est_cost_usd: float = 0.0
    latency_s: float = 0.0
    retries: int = 0


class CreatorState(BaseModel):
    """Executable, versioned, bounded Creator strategy state."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)
    parent_version: int | None = None
    topic_quotas: dict[str, int]
    clue_difficulty_target: float = Field(ge=0.10, le=0.95)
    headline_solvable_ratio: float = Field(ge=0.15, le=0.95)
    familiarity_bias: float = Field(ge=0.10, le=1.00)
    preferred_len_range: tuple[int, int] = (4, 7)
    min_crossings: int = Field(ge=1, le=3)
    persona_difficulty_bias: dict[str, float] = Field(
        default_factory=lambda: {
            "sports_fan": 0.0,
            "entertainment_fan": 0.0,
            "current_affairs_fan": 0.0,
        }
    )
    clue_style_rules: list[str] = Field(default_factory=list, max_length=6)
    avoid_patterns: list[str] = Field(default_factory=list, max_length=6)
    learning_history_summary: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def validate_quotas_and_lengths(self) -> CreatorState:
        allowed = {"sports", "entertainment", "current_affairs", "other"}
        if set(self.topic_quotas.keys()) != allowed:
            raise ValueError(f"topic_quotas must have exact keys {sorted(allowed)}")
        if any(v < 0 or v > 5 for v in self.topic_quotas.values()):
            raise ValueError("Each topic quota must be in [0, 5]")
        if sum(self.topic_quotas.values()) != 8:
            raise ValueError(f"topic_quotas must sum to 8, got {sum(self.topic_quotas.values())}")
        lo, hi = self.preferred_len_range
        if not (3 <= lo <= hi <= 9):
            raise ValueError(f"Invalid preferred_len_range: {self.preferred_len_range}")
        return self


class ParameterDelta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    before: str | int | float | list[str] | dict[str, int] | dict[str, float]
    after: str | int | float | list[str] | dict[str, int] | dict[str, float]
    rationale: str


class StrategyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_summary: str
    failure_patterns: list[str] = Field(default_factory=list)
    proposed_changes: list[ParameterDelta] = Field(default_factory=list)
    applied_changes: list[ParameterDelta] = Field(default_factory=list)
    expected_effect: str = ""
    uncertainty_note: str = ""
    accepted: bool = True
    rejection_reason: str | None = None


class RoundResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    round_num: int = Field(ge=1)
    news_date: str
    puzzle_id: str
    creator_version_before: int
    creator_version_after: int
    creator_state_before: dict
    creator_state_after: dict
    plays: list[GameplayResult]
    total_loss: int = Field(ge=0)
    personas_in_band: int = Field(ge=0, le=3)
    worst_persona_loss: int = Field(ge=0)
    craft_metrics: CraftMetrics
    strategy_update: StrategyUpdate
    llm_usage: LLMUsageStats
    duration_s: float
    player_prompt_sha256: str
    errors_or_notes: list[str] = Field(default_factory=list)


class PairedDateEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    news_date: str
    puzzle_id: str
    repeats: int = 1
    v0_scores: dict[str, int]
    v0_total_loss: int
    v0_in_band: int
    v0_losses_all: list[int] = Field(default_factory=list)
    v0_mean_loss: float = 0.0
    v0_std_loss: float = 0.0
    v0_in_band_all: list[int] = Field(default_factory=list)
    v0_generic_warnings: int = 0
    v0_specificity_avg: float = 0.7
    v5_scores: dict[str, int]
    v5_total_loss: int
    v5_in_band: int
    v5_losses_all: list[int] = Field(default_factory=list)
    v5_mean_loss: float = 0.0
    v5_std_loss: float = 0.0
    v5_in_band_all: list[int] = Field(default_factory=list)
    v5_generic_warnings: int = 0
    v5_specificity_avg: float = 0.7


class EvaluationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    mode: str  # "live" | "mock_offline"
    baseline_version: int
    learned_version: int
    dates: list[str]
    repeats: int = 1
    paired: list[PairedDateEvaluation]
    mean_loss_v0: float
    mean_loss_v5: float
    std_loss_v0: float = 0.0
    std_loss_v5: float = 0.0
    in_band_v0: int
    in_band_v5: int
    total_persona_slots: int
    v0_generic_warnings_total: int = 0
    v5_generic_warnings_total: int = 0
    v0_specificity_avg: float = 0.7
    v5_specificity_avg: float = 0.7
    win_tie_loss_days: str = ""
    absolute_loss_improvement: float
    pct_loss_improvement: float | None
    player_prompt_sha256: str
    llm_usage: LLMUsageStats
