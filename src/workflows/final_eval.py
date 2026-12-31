"""Frozen final 3-day evaluation with repeated independent player passes (V0 vs V5 ablation)."""

from __future__ import annotations

import statistics
from pathlib import Path

from src.agents import CreatorAgent, FixedPlayerAgent
from src.config import DATA_NEWS_DIR, EXPERIMENTS_DIR, SUBMISSION_DIR
from src.crossword import run_official_check_puzzle, validate_submission_dict
from src.evaluation import build_evaluation_result, summarize_round_losses, to_submission_puzzle
from src.learning import load_creator_state
from src.llm import LLMClient
from src.news import load_corpus
from src.schemas import EvaluationResult, PairedDateEvaluation


def render_ablation_md(res: EvaluationResult) -> str:
    pct_str = f"{res.pct_loss_improvement:+.1f}%" if res.pct_loss_improvement is not None else "N/A (V0 loss was 0)"
    lines = [
        f"# Paired Baseline vs. Learned Evaluation — `{res.run_id}`",
        "",
        f"> Mode: **`{res.mode}`** | Baseline: `v{res.baseline_version}` | Frozen Learned: `v{res.learned_version}` | Repeats per puzzle: **`{res.repeats}`**",
        f"> Fixed Player Prompt SHA-256: `{res.player_prompt_sha256[:16]}...`",
        "",
        "| Unseen Date | Puzzle ID | V0 Pass-1 (S/E/CA) | V0 Mean±Std Loss | V0 Generic | V5 Pass-1 (S/E/CA) | V5 Mean±Std Loss | V5 Generic |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for p in res.paired:
        v0_s = f"{p.v0_scores['sports_fan']}/{p.v0_scores['entertainment_fan']}/{p.v0_scores['current_affairs_fan']}"
        v5_s = f"{p.v5_scores['sports_fan']}/{p.v5_scores['entertainment_fan']}/{p.v5_scores['current_affairs_fan']}"
        lines.append(
            f"| {p.news_date} | `{p.puzzle_id}` | {v0_s} | {p.v0_mean_loss:.2f}±{p.v0_std_loss:.2f} | {p.v0_generic_warnings} "
            f"| {v5_s} | {p.v5_mean_loss:.2f}±{p.v5_std_loss:.2f} | {p.v5_generic_warnings} |"
        )
    lines.extend([
        "",
        "## Aggregate Summary",
        f"- **Mean total loss across all repeated runs:** V0 = **`{res.mean_loss_v0:.2f}±{res.std_loss_v0:.2f}`** → "
        f"V5 = **`{res.mean_loss_v5:.2f}±{res.std_loss_v5:.2f}`** (delta = **`{res.absolute_loss_improvement:+.2f}`**, {pct_str})",
        f"- **Day-level V5 vs V0 record:** **`{res.win_tie_loss_days}`**",
        f"- **Persona-puzzle slots in target band `[5, 6]`:** V0 = **`{res.in_band_v0}/{res.total_persona_slots}`** → "
        f"V5 = **`{res.in_band_v5}/{res.total_persona_slots}`**",
        f"- **News-specificity avg:** V0 = `{res.v0_specificity_avg:.3f}` → V5 = `{res.v5_specificity_avg:.3f}` | "
        f"**Generic filler noun warnings:** V0 = `{res.v0_generic_warnings_total}` → V5 = `{res.v5_generic_warnings_total}`",
        f"- **LLM usage:** {res.llm_usage.calls} calls, {res.llm_usage.input_tokens:,} in / "
        f"{res.llm_usage.output_tokens:,} out tokens (est. `${res.llm_usage.est_cost_usd:.4f}`)",
        "",
        "> **Statistical caveat:** Repeated player passes quantify solver variance on each puzzle, "
        "but `n=3` distinct unseen dates remains small — do **not** claim formal statistical significance from `n=3` dates alone. "
        "Submission JSONs (`final-1..3.json`) always record **Pass #1** deterministically (never cherry-picked).",
        "",
    ])
    return "\n".join(lines)


def run_final_evaluation(
    *,
    run_id: str,
    train_dates: list[str],
    final_dates: list[str],
    baseline_state_path: Path,
    learned_state_path: Path,
    llm: LLMClient,
    mode: str = "live",
    repeats: int = 1,
    creator_temperature: float = 0.25,
    player_temperature: float = 0.0,
    seed: int = 42,
    news_dir: Path = DATA_NEWS_DIR,
    output_dir: Path = SUBMISSION_DIR,
    experiments_dir: Path = EXPERIMENTS_DIR,
    refine_clues: bool = True,
) -> tuple[EvaluationResult, list[Path]]:
    """Run paired frozen V0 vs V5 evaluation with `repeats` fresh player passes; emit final-1..3.json from V5 Pass #1."""
    if len(final_dates) != 3 or len(set(final_dates)) != 3:
        raise ValueError(f"Final evaluation requires exactly 3 distinct unseen dates, got {final_dates}")
    if repeats < 1 or repeats > 5:
        raise ValueError(f"repeats must be in [1, 5], got {repeats}")
    overlap = set(train_dates) & set(final_dates)
    if overlap:
        raise ValueError(f"Data leakage! Final dates overlap training dates: {sorted(overlap)}")

    v0_state = load_creator_state(baseline_state_path)
    v5_state = load_creator_state(learned_state_path)
    v5_snapshot_before = v5_state.model_dump_json()

    output_dir.mkdir(parents=True, exist_ok=True)
    exp_dir = experiments_dir / run_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    creator = CreatorAgent(llm=llm, temperature=creator_temperature, seed=seed + 500)
    player = FixedPlayerAgent(llm=llm, temperature=player_temperature)
    usage_before = llm.snapshot_usage()

    paired: list[PairedDateEvaluation] = []
    final_paths: list[Path] = []

    for idx, news_date in enumerate(final_dates, start=1):
        corpus = load_corpus(news_date, news_dir)
        if corpus is None:
            raise FileNotFoundError(
                f"Cached news corpus missing for unseen final date {news_date} in {news_dir}."
            )
        puzzle_id = f"final-{idx}"

        # Baseline V0 (frozen) + `repeats` independent zero-memory player passes
        p_v0 = creator.create_puzzle(
            puzzle_id=f"baseline-{idx}",
            corpus=corpus,
            state=v0_state,
            seed_offset=idx * 101,
            refine_clues=refine_clues,
        )
        v0_losses_all: list[int] = []
        v0_in_band_all: list[int] = []
        plays_v0_pass1 = None
        for rep in range(repeats):
            pl_rep = player.play_all_personas(p_v0, corpus)
            lo_rep, in_rep, _ = summarize_round_losses(pl_rep)
            v0_losses_all.append(lo_rep)
            v0_in_band_all.append(in_rep)
            if rep == 0:
                plays_v0_pass1 = pl_rep
        assert plays_v0_pass1 is not None
        sub_v0 = to_submission_puzzle(p_v0, plays_v0_pass1)
        (exp_dir / f"baseline_v0_day_{idx}.json").write_text(
            sub_v0.model_dump_json(indent=2), encoding="utf-8"
        )

        # Learned V5 (frozen) + `repeats` independent zero-memory player passes
        p_v5 = creator.create_puzzle(
            puzzle_id=puzzle_id,
            corpus=corpus,
            state=v5_state,
            seed_offset=idx * 101,
            refine_clues=refine_clues,
        )
        v5_losses_all: list[int] = []
        v5_in_band_all: list[int] = []
        plays_v5_pass1 = None
        for rep in range(repeats):
            pl_rep = player.play_all_personas(p_v5, corpus)
            lo_rep, in_rep, _ = summarize_round_losses(pl_rep)
            v5_losses_all.append(lo_rep)
            v5_in_band_all.append(in_rep)
            if rep == 0:
                plays_v5_pass1 = pl_rep
        assert plays_v5_pass1 is not None
        # Deterministic Pass #1 becomes final submission file (zero cherry-picking!)
        sub_v5 = to_submission_puzzle(p_v5, plays_v5_pass1)

        in_errs = validate_submission_dict(sub_v5.model_dump())
        if in_errs:
            raise RuntimeError(f"{puzzle_id} failed validation: {in_errs}")

        out_path = output_dir / f"{puzzle_id}.json"
        out_path.write_text(sub_v5.model_dump_json(indent=2), encoding="utf-8")
        (exp_dir / f"{puzzle_id}_private.json").write_text(
            p_v5.model_dump_json(indent=2), encoding="utf-8"
        )
        final_paths.append(out_path)

        paired.append(
            PairedDateEvaluation(
                news_date=news_date,
                puzzle_id=puzzle_id,
                repeats=repeats,
                v0_scores={pl.persona: pl.words_solved for pl in plays_v0_pass1},
                v0_total_loss=v0_losses_all[0],
                v0_in_band=v0_in_band_all[0],
                v0_losses_all=v0_losses_all,
                v0_mean_loss=round(statistics.mean(v0_losses_all), 3),
                v0_std_loss=round(statistics.pstdev(v0_losses_all) if len(v0_losses_all) > 1 else 0.0, 3),
                v0_in_band_all=v0_in_band_all,
                v0_generic_warnings=len(p_v0.craft_metrics.generic_answer_warnings),
                v0_specificity_avg=p_v0.craft_metrics.news_specificity_avg,
                v5_scores={pl.persona: pl.words_solved for pl in plays_v5_pass1},
                v5_total_loss=v5_losses_all[0],
                v5_in_band=v5_in_band_all[0],
                v5_losses_all=v5_losses_all,
                v5_mean_loss=round(statistics.mean(v5_losses_all), 3),
                v5_std_loss=round(statistics.pstdev(v5_losses_all) if len(v5_losses_all) > 1 else 0.0, 3),
                v5_in_band_all=v5_in_band_all,
                v5_generic_warnings=len(p_v5.craft_metrics.generic_answer_warnings),
                v5_specificity_avg=p_v5.craft_metrics.news_specificity_avg,
            )
        )

    ok_off, off_out = run_official_check_puzzle(final_paths)
    if not ok_off:
        raise RuntimeError(f"Official check_puzzle.py FAILED on final outputs:\n{off_out}")

    if v5_state.model_dump_json() != v5_snapshot_before:
        raise AssertionError("CRITICAL: Frozen learned state mutated during evaluation!")

    after_u = llm.snapshot_usage()
    eval_usage = after_u.model_copy(
        update={
            "calls": after_u.calls - usage_before.calls,
            "input_tokens": after_u.input_tokens - usage_before.input_tokens,
            "output_tokens": after_u.output_tokens - usage_before.output_tokens,
            "est_cost_usd": round(after_u.est_cost_usd - usage_before.est_cost_usd, 6),
            "latency_s": round(after_u.latency_s - usage_before.latency_s, 4),
            "retries": after_u.retries - usage_before.retries,
        }
    )
    result = build_evaluation_result(
        run_id=run_id,
        mode=mode,
        baseline_version=v0_state.version,
        learned_version=v5_state.version,
        paired=paired,
        player_prompt_sha256=player.fingerprint,
        llm_usage=eval_usage,
        repeats=repeats,
    )
    (exp_dir / "ablation_v0_vs_v5.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
    (exp_dir / "ablation_v0_vs_v5.md").write_text(render_ablation_md(result), encoding="utf-8")
    return result, final_paths
