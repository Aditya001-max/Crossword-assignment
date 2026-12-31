"""Evaluation metrics and paired repeated-pass baseline-vs-learned statistics."""

from __future__ import annotations

import statistics

from src.schemas import EvaluationResult, GameplayResult, LLMUsageStats, PairedDateEvaluation


def summarize_round_losses(plays: list[GameplayResult]) -> tuple[int, int, int]:
    """Return (total_loss, personas_in_band, worst_persona_loss)."""
    losses = [p.persona_loss for p in plays]
    return sum(losses), sum(1 for lo in losses if lo == 0), max(losses) if losses else 0


def build_evaluation_result(
    *,
    run_id: str,
    mode: str,
    baseline_version: int,
    learned_version: int,
    paired: list[PairedDateEvaluation],
    player_prompt_sha256: str,
    llm_usage: LLMUsageStats,
    repeats: int = 1,
) -> EvaluationResult:
    all_v0 = [x for p in paired for x in (p.v0_losses_all or [p.v0_total_loss])]
    all_v5 = [x for p in paired for x in (p.v5_losses_all or [p.v5_total_loss])]
    mean_v0 = statistics.mean(all_v0) if all_v0 else 0.0
    mean_v5 = statistics.mean(all_v5) if all_v5 else 0.0
    std_v0 = statistics.pstdev(all_v0) if len(all_v0) > 1 else 0.0
    std_v5 = statistics.pstdev(all_v5) if len(all_v5) > 1 else 0.0
    abs_imp = round(mean_v0 - mean_v5, 4)
    pct_imp = round((abs_imp / mean_v0) * 100.0, 2) if mean_v0 > 0 else None

    wins = sum(1 for p in paired if (p.v5_mean_loss or p.v5_total_loss) < (p.v0_mean_loss or p.v0_total_loss))
    ties = sum(1 for p in paired if (p.v5_mean_loss or p.v5_total_loss) == (p.v0_mean_loss or p.v0_total_loss))
    losses = len(paired) - wins - ties

    in_v0 = sum(sum(p.v0_in_band_all or [p.v0_in_band]) for p in paired)
    in_v5 = sum(sum(p.v5_in_band_all or [p.v5_in_band]) for p in paired)
    total_slots = len(all_v0) * 3

    spec_v0 = statistics.mean(p.v0_specificity_avg for p in paired) if paired else 0.0
    spec_v5 = statistics.mean(p.v5_specificity_avg for p in paired) if paired else 0.0

    return EvaluationResult(
        run_id=run_id,
        mode=mode,
        baseline_version=baseline_version,
        learned_version=learned_version,
        dates=[p.news_date for p in paired],
        repeats=repeats,
        paired=paired,
        mean_loss_v0=round(mean_v0, 4),
        mean_loss_v5=round(mean_v5, 4),
        std_loss_v0=round(std_v0, 4),
        std_loss_v5=round(std_v5, 4),
        in_band_v0=in_v0,
        in_band_v5=in_v5,
        total_persona_slots=total_slots,
        v0_generic_warnings_total=sum(p.v0_generic_warnings for p in paired),
        v5_generic_warnings_total=sum(p.v5_generic_warnings for p in paired),
        v0_specificity_avg=round(spec_v0, 3),
        v5_specificity_avg=round(spec_v5, 3),
        win_tie_loss_days=f"{wins}W-{ties}T-{losses}L",
        absolute_loss_improvement=abs_imp,
        pct_loss_improvement=pct_imp,
        player_prompt_sha256=player_prompt_sha256,
        llm_usage=llm_usage,
    )
