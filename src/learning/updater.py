"""Hybrid bounded CreatorState updater (deterministic calibration + structured LLM reflection)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from src.config import PROMPTS_DIR
from src.learning.analyzer import GameplayAnalysis, analyze_gameplay
from src.llm import LLMClient
from src.schemas import (
    CreatorState,
    GameplayResult,
    ParameterDelta,
    PrivatePuzzle,
    StrategyUpdate,
)

# Forbidden phrases preventing creator from gaming difficulty via bad/unfair rules or touching player
FORBIDDEN_RULE_PATTERNS = (
    re.compile(r"\bimpossible\b|\bgibberish\b|\brandom letters\b|\bunsolvable\b", re.IGNORECASE),
    re.compile(r"\bmodify player\b|\bchange miss limit\b|\bweaken player\b|\bleak answer\b", re.IGNORECASE),
    re.compile(r"\bignore check_puzzle\b|\bdisable validator\b", re.IGNORECASE),
    re.compile(r"\babstract\b.*\bnoun|\bgeneric\b.*\bdictionary|\bvague synonym\b", re.IGNORECASE),
)

MAX_STEP_DIFFICULTY = 0.10
MAX_STEP_HEADLINE_RATIO = 0.12
MAX_STEP_FAMILIARITY = 0.10


def _damped_step(current: float, raw_delta: float, max_step: float, lo: float, hi: float) -> float:
    """Bidirectional bounded update with boundary damping to prevent abrupt saturation!

    Slows step size as `current` nears `hi` (upward) or `lo` (downward), while staying
    100% responsive in the opposite direction when calibration overshoots.
    """
    d = _bound_delta(raw_delta, max_step)
    if d > 0:
        headroom = max(0.0, (hi - current) / (hi - lo))
        d *= 0.35 + 0.65 * headroom
    elif d < 0:
        headroom = max(0.0, (current - lo) / (hi - lo))
        d *= 0.35 + 0.65 * headroom
    return _clamp(current + d, lo, hi)


class _ProposedPatch(BaseModel):
    evidence_summary: str
    failure_patterns: list[str] = Field(default_factory=list)
    difficulty_delta: float = Field(default=0.0, ge=-0.3, le=0.3)
    headline_ratio_delta: float = Field(default=0.0, ge=-0.3, le=0.3)
    familiarity_delta: float = Field(default=0.0, ge=-0.3, le=0.3)
    topic_quota_shift: dict[str, int] = Field(default_factory=dict)
    add_clue_rules: list[str] = Field(default_factory=list)
    remove_clue_rules: list[str] = Field(default_factory=list)
    add_avoid_patterns: list[str] = Field(default_factory=list)
    expected_effect: str = ""
    uncertainty_note: str = ""


def _clamp(val: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, val)), 3)


def _bound_delta(delta: float, max_abs: float) -> float:
    return max(-max_abs, min(max_abs, delta))


def _is_rule_safe(text: str) -> bool:
    t = text.strip()
    if len(t) < 8 or len(t) > 180:
        return False
    return not any(p.search(t) for p in FORBIDDEN_RULE_PATTERNS)


def _apply_quota_shift(quotas: dict[str, int], shift: dict[str, int]) -> dict[str, int]:
    """Apply zero-sum small quota adjustment; reject raw non-zero-sum or out-of-range shifts."""
    if not shift:
        return dict(quotas)
    allowed = set(quotas.keys())
    if any(k not in allowed for k in shift):
        return dict(quotas)
    raw = {k: int(v) for k, v in shift.items()}
    # Validate sum == 0 BEFORE clamping (prevents silently turning {"sports": 2, "other": -1} into valid!)
    if sum(raw.values()) != 0:
        return dict(quotas)
    bounded = {k: max(-1, min(1, v)) for k, v in raw.items()}
    if sum(bounded.values()) != 0:
        return dict(quotas)
    candidate = {k: quotas[k] + bounded.get(k, 0) for k in quotas}
    if any(v < 0 or v > 5 for v in candidate.values()) or sum(candidate.values()) != 8:
        return dict(quotas)
    return candidate


def _compute_persona_bias_update(
    current: dict[str, float], plays: list[GameplayResult]
) -> dict[str, float]:
    """Online statistical adjustment toward [5, 6] per persona (small damped step)."""
    updated = dict(current)
    for play in plays:
        if play.words_solved < 5:
            # Too hard -> lower difficulty bias slightly (makes topic more familiar)
            step = -0.08 * min(5 - play.words_solved, 3) / 3.0
        elif play.words_solved > 6:
            # Too easy -> raise difficulty bias slightly
            step = 0.08 * min(play.words_solved - 6, 2) / 2.0
        else:
            # In band -> gently decay bias toward neutral
            step = -0.15 * updated.get(play.persona, 0.0)
        updated[play.persona] = _clamp(updated.get(play.persona, 0.0) + step, -0.6, 0.6)
    return updated


def apply_validated_patch(
    state: CreatorState,
    patch: _ProposedPatch,
    analysis: GameplayAnalysis,
    plays: list[GameplayResult],
) -> tuple[CreatorState, StrategyUpdate]:
    """Apply bounded deterministic + LLM-proposed updates. Records exact ParameterDeltas."""
    applied: list[ParameterDelta] = []
    proposed: list[ParameterDelta] = []
    rejected_notes: list[str] = []

    def _record_delta(field: str, before: Any, after: Any, rationale: str) -> None:
        d = ParameterDelta(field=field, before=before, after=after, rationale=rationale)
        proposed.append(d)
        if before != after:
            applied.append(d)

    # 1. Clue difficulty target (damped bidirectional update — prevents 0.90 wall saturation!)
    new_diff = _damped_step(
        state.clue_difficulty_target, patch.difficulty_delta, MAX_STEP_DIFFICULTY, 0.15, 0.88
    )
    _record_delta(
        "clue_difficulty_target",
        state.clue_difficulty_target,
        new_diff,
        f"Damped bidirectional update from raw delta {patch.difficulty_delta:+.3f} (loss={analysis.total_loss})",
    )

    # 2. Headline-solvable ratio (damped bidirectional)
    new_hv = _damped_step(
        state.headline_solvable_ratio, patch.headline_ratio_delta, MAX_STEP_HEADLINE_RATIO, 0.20, 0.90
    )
    _record_delta(
        "headline_solvable_ratio",
        state.headline_solvable_ratio,
        new_hv,
        f"Damped bidirectional update from raw delta {patch.headline_ratio_delta:+.3f}",
    )

    # 3. Familiarity bias (damped bidirectional)
    new_fam = _damped_step(
        state.familiarity_bias, patch.familiarity_delta, MAX_STEP_FAMILIARITY, 0.20, 0.95
    )
    _record_delta(
        "familiarity_bias",
        state.familiarity_bias,
        new_fam,
        f"Damped bidirectional update from raw delta {patch.familiarity_delta:+.3f}",
    )

    # 4. Topic quotas (strictly zero-sum, sum == 8)
    new_quotas = _apply_quota_shift(state.topic_quotas, patch.topic_quota_shift)
    if patch.topic_quota_shift and new_quotas == state.topic_quotas:
        rejected_notes.append(f"Ignored invalid/non-zero-sum topic_quota_shift={patch.topic_quota_shift}")
    elif new_quotas != state.topic_quotas:
        _record_delta("topic_quotas", state.topic_quotas, new_quotas, "Zero-sum rebalance toward under/over-solving topics")

    # 5. Online statistical persona difficulty bias
    new_p_bias = _compute_persona_bias_update(state.persona_difficulty_bias, plays)
    if new_p_bias != state.persona_difficulty_bias:
        _record_delta(
            "persona_difficulty_bias",
            state.persona_difficulty_bias,
            new_p_bias,
            "Online damped adjustment toward [5, 6] target per persona",
        )

    # 6. Clue style rules (max 2 adds, safe filter, cap 6 total)
    new_rules = [r for r in state.clue_style_rules if r not in set(patch.remove_clue_rules)]
    for rule in patch.add_clue_rules[:2]:
        if _is_rule_safe(rule):
            cleaned = rule.strip()
            if cleaned not in new_rules:
                new_rules.append(cleaned)
        else:
            rejected_notes.append(f"Rejected unsafe/invalid clue rule: {rule!r}")
    new_rules = new_rules[-6:]
    if new_rules != state.clue_style_rules:
        _record_delta("clue_style_rules", state.clue_style_rules, new_rules, "Updated concise clue guidelines from play evidence")

    # 7. Avoid patterns (max 2 adds, safe filter, cap 6 total)
    new_avoids = list(state.avoid_patterns)
    for pat in patch.add_avoid_patterns[:2]:
        if _is_rule_safe(pat):
            cleaned = pat.strip()
            if cleaned not in new_avoids:
                new_avoids.append(cleaned)
        else:
            rejected_notes.append(f"Rejected unsafe/invalid avoid pattern: {pat!r}")
    new_avoids = new_avoids[-6:]
    if new_avoids != state.avoid_patterns:
        _record_delta("avoid_patterns", state.avoid_patterns, new_avoids, "Recorded failure pattern to avoid")

    scores_str = ", ".join(f"{p.persona}={p.words_solved}" for p in plays)
    summary_line = f"v{state.version}->v{state.version+1} (loss={analysis.total_loss}; {scores_str}): {patch.evidence_summary[:140]}"
    new_history = [*state.learning_history_summary, summary_line][-10:]

    new_state = CreatorState(
        version=state.version + 1,
        parent_version=state.version,
        topic_quotas=new_quotas,
        clue_difficulty_target=new_diff,
        headline_solvable_ratio=new_hv,
        familiarity_bias=new_fam,
        preferred_len_range=state.preferred_len_range,
        min_crossings=state.min_crossings,
        persona_difficulty_bias=new_p_bias,
        clue_style_rules=new_rules,
        avoid_patterns=new_avoids,
        learning_history_summary=new_history,
    )
    update = StrategyUpdate(
        evidence_summary=patch.evidence_summary,
        failure_patterns=patch.failure_patterns,
        proposed_changes=proposed,
        applied_changes=applied,
        expected_effect=patch.expected_effect,
        uncertainty_note=patch.uncertainty_note,
        accepted=True,
        rejection_reason="; ".join(rejected_notes) if rejected_notes else None,
    )
    return new_state, update


class CreatorLearner:
    """Autonomous post-round reflector & bounded CreatorState updater."""

    def __init__(self, llm: LLMClient, temperature: float = 0.2) -> None:
        self._llm = llm
        self._temperature = temperature
        self._system_template = (PROMPTS_DIR / "reflector_system.txt").read_text(encoding="utf-8")

    def learn_from_round(
        self,
        *,
        state: CreatorState,
        puzzle: PrivatePuzzle,
        plays: list[GameplayResult],
    ) -> tuple[CreatorState, StrategyUpdate, GameplayAnalysis]:
        if not plays:
            raise ValueError("Cannot update CreatorState without gameplay feedback.")
        analysis = analyze_gameplay(puzzle, plays)
        system_prompt = self._system_template.format(version=state.version)
        puzzle_features = [
            {
                "id": w.id,
                "topic": w.topic,
                "length": len(w.answer),
                "clue": w.clue,
                "headline_visible": ev.headline_contains_answer,
            }
            for w, ev in zip(puzzle.words, puzzle.evidences, strict=True)
        ]
        user_prompt = (
            f"CURRENT CREATOR STATE (v{state.version}):\n{state.model_dump_json(indent=2)}\n\n"
            f"PUZZLE FEATURES ({puzzle.puzzle_id}, {puzzle.news_date}):\n{json.dumps(puzzle_features, indent=2)}\n\n"
            f"GAMEPLAY ANALYSIS:\n{json.dumps(analysis.to_dict(), indent=2)}\n\n"
            f"Propose a small, evidence-grounded StrategyUpdate patch to move all 3 personas toward 5-6 solved words. "
            f"Remember: if a persona is too hard (0-4), lower difficulty_delta and/or raise headline_ratio_delta & familiarity_delta. "
            f"If too easy (7-8), raise difficulty_delta and/or lower headline_ratio_delta & familiarity_delta."
        )
        try:
            patch = self._llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=_ProposedPatch,
                temperature=self._temperature,
                purpose="creator_reflect",
            )
            new_state, update = apply_validated_patch(state, patch, analysis, plays)
            return new_state, update, analysis
        except Exception as exc:
            # Rollback safety: keep state unchanged, record rejection explicitly
            update = StrategyUpdate(
                evidence_summary="Reflection failed validation; state preserved unchanged.",
                accepted=False,
                rejection_reason=str(exc)[:300],
            )
            return state, update, analysis
