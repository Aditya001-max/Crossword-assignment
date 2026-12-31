"""One-command autonomous 5-round self-improvement training loop."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from src.agents import CreatorAgent, FixedPlayerAgent
from src.config import CONFIG_DIR, DATA_NEWS_DIR, EXPERIMENTS_DIR, LOGS_DIR, STATE_DIR
from src.crossword import check_submission_with_official, validate_submission_dict
from src.evaluation import summarize_round_losses, to_submission_puzzle
from src.learning import CreatorLearner, load_creator_state, save_creator_state
from src.llm import LLMClient
from src.news import load_corpus
from src.schemas import CreatorState, LLMUsageStats, RoundResult


def _diff_usage(after: LLMUsageStats, before: LLMUsageStats) -> LLMUsageStats:
    return LLMUsageStats(
        calls=after.calls - before.calls,
        input_tokens=after.input_tokens - before.input_tokens,
        output_tokens=after.output_tokens - before.output_tokens,
        est_cost_usd=round(after.est_cost_usd - before.est_cost_usd, 6),
        latency_s=round(after.latency_s - before.latency_s, 4),
        retries=after.retries - before.retries,
    )


def render_improvement_log_md(rounds: list[RoundResult], run_id: str, mode: str) -> str:
    lines = [
        f"# Improvement Log — `{run_id}`",
        "",
        f"> Mode: **`{mode}`** | Rounds: `{len(rounds)}` | Target per persona: **5–6 words solved**",
        "> Loss formula: `persona_loss = max(0, 5 - solved, solved - 6)`",
        "",
        "| Round | News Date | Creator Ver | Sports | Entertainment | Current Affairs | Total Loss | In Band | Key Changes Applied |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |",
    ]
    def _cell(scores_map: dict, pid: str) -> str:
        p = scores_map[pid]
        gu = " (GU)" if p.gave_up else ""
        return f"{p.words_solved}/8{gu}"

    for r in rounds:
        scores = {p.persona: p for p in r.plays}

        changes = "; ".join(
            f"`{c.field}`: {c.before} → {c.after}" for c in r.strategy_update.applied_changes
        ) or "(none)"
        lines.append(
            f"| {r.round_num} | {r.news_date} | v{r.creator_version_before}→v{r.creator_version_after} "
            f"| {_cell(scores, 'sports_fan')} | {_cell(scores, 'entertainment_fan')} | {_cell(scores, 'current_affairs_fan')} "
            f"| {r.total_loss} | {r.personas_in_band}/3 | {changes[:220]} |"
        )
    lines.append("")
    lines.append("## Per-Round Evidence & Reflections")
    for r in rounds:
        lines.extend([
            "",
            f"### Round {r.round_num} (`{r.news_date}`, `{r.puzzle_id}`)",
            f"- **Player prompt hash:** `{r.player_prompt_sha256[:16]}...`",
            f"- **Evidence summary:** {r.strategy_update.evidence_summary}",
            f"- **Expected effect:** {r.strategy_update.expected_effect or 'N/A'}",
            f"- **Uncertainty / caveats:** {r.strategy_update.uncertainty_note or 'N/A'}",
            f"- **LLM usage:** {r.llm_usage.calls} calls, {r.llm_usage.input_tokens} in / {r.llm_usage.output_tokens} out tokens, est. ${r.llm_usage.est_cost_usd:.4f}",
        ])
        if r.strategy_update.rejection_reason:
            lines.append(f"- **Rejected elements:** {r.strategy_update.rejection_reason}")
    lines.append("")
    return "\n".join(lines)


def run_training_loop(
    *,
    dates: list[str],
    run_id: str,
    llm: LLMClient,
    mode: str = "live",
    creator_temperature: float = 0.25,
    player_temperature: float = 0.0,
    seed: int = 42,
    initial_state_path: Path = CONFIG_DIR / "creator_state_v0.json",
    news_dir: Path = DATA_NEWS_DIR,
    experiments_dir: Path = EXPERIMENTS_DIR,
    state_dir: Path = STATE_DIR,
    logs_dir: Path = LOGS_DIR,
    refine_clues: bool = True,
) -> tuple[CreatorState, list[RoundResult]]:
    """Run all N training rounds autonomously in a single call with zero manual edits."""
    if len(set(dates)) != len(dates):
        raise ValueError(f"Training dates must all be distinct! Got: {dates}")

    exp_dir = experiments_dir / run_id
    run_state_dir = state_dir / "runs" / run_id
    run_log_dir = logs_dir / run_id
    for d in (exp_dir, run_state_dir, run_log_dir):
        d.mkdir(parents=True, exist_ok=True)

    state = load_creator_state(initial_state_path)
    save_creator_state(state, run_state_dir / "creator_state_v0.json")

    creator = CreatorAgent(llm=llm, temperature=creator_temperature, seed=seed)
    player = FixedPlayerAgent(llm=llm, temperature=player_temperature)
    learner = CreatorLearner(llm=llm, temperature=0.2)

    manifest = {
        "run_id": run_id,
        "mode": mode,
        "started_at": datetime.now(UTC).isoformat(),
        "dates": dates,
        "model": llm.model_name,
        "creator_temperature": creator_temperature,
        "player_temperature": player_temperature,
        "seed": seed,
        "player_prompt_sha256": player.fingerprint,
        "initial_state_version": state.version,
    }
    (run_log_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    rounds: list[RoundResult] = []
    for idx, news_date in enumerate(dates, start=1):
        t0 = time.perf_counter()
        usage_before = llm.snapshot_usage()
        corpus = load_corpus(news_date, news_dir)
        if corpus is None:
            raise FileNotFoundError(
                f"Cached news corpus missing for {news_date} in {news_dir}. "
                f"Run 'python main.py fetch-news --dates {news_date}' first."
            )
        state_before = state.model_copy(deep=True)
        puzzle_id = f"train-{idx}"
        private_puzzle = creator.create_puzzle(
            puzzle_id=puzzle_id,
            corpus=corpus,
            state=state,
            seed_offset=idx * 31,
            refine_clues=refine_clues,
        )
        plays = player.play_all_personas(private_puzzle, corpus)
        sub_puzzle = to_submission_puzzle(private_puzzle, plays)

        # Dual validation gate (in-process + unmodified official check_puzzle.py)
        in_errs = validate_submission_dict(sub_puzzle.model_dump())
        if in_errs:
            raise RuntimeError(f"Round {idx} puzzle failed validation: {in_errs}")
        ok_off, off_out = check_submission_with_official(sub_puzzle)
        if not ok_off:
            raise RuntimeError(f"Round {idx} puzzle failed official check_puzzle.py: {off_out}")

        # Persist round puzzle artifacts
        (exp_dir / f"round_{idx}_submission.json").write_text(
            sub_puzzle.model_dump_json(indent=2), encoding="utf-8"
        )
        (exp_dir / f"round_{idx}_private.json").write_text(
            private_puzzle.model_dump_json(indent=2), encoding="utf-8"
        )

        # Autonomous gameplay-only learning update
        next_state, strategy_update, _ = learner.learn_from_round(
            state=state, puzzle=private_puzzle, plays=plays
        )
        save_creator_state(next_state, run_state_dir / f"creator_state_v{next_state.version}.json")

        total_loss, in_band, worst_loss = summarize_round_losses(plays)
        usage_round = _diff_usage(llm.snapshot_usage(), usage_before)
        rr = RoundResult(
            round_num=idx,
            news_date=news_date,
            puzzle_id=puzzle_id,
            creator_version_before=state_before.version,
            creator_version_after=next_state.version,
            creator_state_before=state_before.model_dump(),
            creator_state_after=next_state.model_dump(),
            plays=plays,
            total_loss=total_loss,
            personas_in_band=in_band,
            worst_persona_loss=worst_loss,
            craft_metrics=private_puzzle.craft_metrics,
            strategy_update=strategy_update,
            llm_usage=usage_round,
            duration_s=round(time.perf_counter() - t0, 3),
            player_prompt_sha256=player.fingerprint,
        )
        rounds.append(rr)
        state = next_state

        # Append structured progress incrementally so crashes never erase prior rounds
        (exp_dir / "improvement_log.json").write_text(
            json.dumps([r.model_dump() for r in rounds], indent=2), encoding="utf-8"
        )
        (exp_dir / "improvement_log.md").write_text(
            render_improvement_log_md(rounds, run_id, mode), encoding="utf-8"
        )

    save_creator_state(state, run_state_dir / "creator_state_final_frozen.json")
    manifest["finished_at"] = datetime.now(UTC).isoformat()
    manifest["final_state_version"] = state.version
    manifest["total_usage"] = llm.snapshot_usage().model_dump()
    (run_log_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return state, rounds
