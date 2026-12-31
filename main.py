"""Single-entry CLI for the Autonomous Self-Improving News Crossword Engine.

Examples:
    python main.py fetch-news --dates 2026-12-23 2026-12-24 ...
    python main.py train --rounds 5 --dates 2026-12-23 2026-12-24 2026-12-25 2026-12-26 2026-12-27
    python main.py evaluate --run-id official-v1 --train-dates ... --final-dates 2026-12-28 2026-12-29 2026-12-30
    python main.py validate submission/final-1.json submission/final-2.json submission/final-3.json
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from src.config import CONFIG_DIR, EXPERIMENTS_DIR, STATE_DIR, SUBMISSION_DIR, Settings
from src.crossword import run_official_check_puzzle
from src.llm import build_llm_client
from src.news import GuardianNewsClient
from src.workflows import (
    build_validation_and_checklist,
    generate_technical_report_pdf,
    run_final_evaluation,
    run_training_loop,
)


def _cmd_fetch_news(args: argparse.Namespace) -> int:
    settings = Settings()
    client = GuardianNewsClient(api_key=settings.guardian_api_key, timeout_s=settings.request_timeout_s)
    for d in args.dates:
        corpus = client.fetch_day(d, per_topic=args.per_topic, force_refresh=args.force)
        print(f"OK {d}: {len(corpus.articles)} verified articles (sha256={corpus.sha256[:12]}...)")
    return 0


def _cmd_train(args: argparse.Namespace) -> int:
    settings = Settings()
    if settings.llm_provider == "mock":
        print("ERROR: 'train' requires a live LLM_PROVIDER in .env (anthropic|gemini|openai).", file=sys.stderr)
        return 2
    dates = args.dates
    if len(dates) != args.rounds:
        print(f"ERROR: Expected {args.rounds} --dates, got {len(dates)}.", file=sys.stderr)
        return 2
    run_id = args.run_id or f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    llm = build_llm_client(settings)
    final_state, rounds = run_training_loop(
        dates=dates,
        run_id=run_id,
        llm=llm,
        mode="live",
        creator_temperature=settings.creator_temperature,
        player_temperature=settings.player_temperature,
        seed=settings.random_seed,
    )
    print(f"DONE train run_id={run_id}: {len(rounds)} rounds, final_state=v{final_state.version}")
    print(f"Improvement log: {EXPERIMENTS_DIR / run_id / 'improvement_log.md'}")
    print(f"Frozen state:    {STATE_DIR / 'runs' / run_id / 'creator_state_final_frozen.json'}")
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    settings = Settings()
    if settings.llm_provider == "mock":
        print("ERROR: 'evaluate' requires a live LLM_PROVIDER in .env (anthropic|gemini|openai).", file=sys.stderr)
        return 2
    run_id = args.run_id
    learned_path = (
        Path(args.learned_state)
        if args.learned_state
        else STATE_DIR / "runs" / run_id / "creator_state_final_frozen.json"
    )
    baseline_path = Path(args.baseline_state) if args.baseline_state else CONFIG_DIR / "creator_state_v0.json"
    llm = build_llm_client(settings)
    res, final_paths = run_final_evaluation(
        run_id=run_id,
        train_dates=args.train_dates,
        final_dates=args.final_dates,
        baseline_state_path=baseline_path,
        learned_state_path=learned_path,
        llm=llm,
        mode="live",
        repeats=args.repeats,
        creator_temperature=settings.creator_temperature,
        player_temperature=settings.player_temperature,
        seed=settings.random_seed,
        output_dir=SUBMISSION_DIR,
    )
    exp_dir = EXPERIMENTS_DIR / run_id
    build_validation_and_checklist(
        final_paths=final_paths,
        improvement_log_json=exp_dir / "improvement_log.json",
        improvement_log_md=exp_dir / "improvement_log.md",
        output_dir=SUBMISSION_DIR,
    )
    pdf_path = generate_technical_report_pdf(
        improvement_log_json=exp_dir / "improvement_log.json",
        ablation_json=exp_dir / "ablation_v0_vs_v5.json",
        output_pdf=SUBMISSION_DIR / "technical_report.pdf",
    )
    print(
        f"DONE evaluate run_id={run_id}: mean_loss V0={res.mean_loss_v0:.2f} -> V5={res.mean_loss_v5:.2f} "
        f"| in_band V0={res.in_band_v0}/{res.total_persona_slots} -> V5={res.in_band_v5}/{res.total_persona_slots}"
    )
    print(f"Submission files written to: {SUBMISSION_DIR} (PDF: {pdf_path.name})")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    exp_dir = EXPERIMENTS_DIR / args.run_id
    out_pdf = Path(args.output) if args.output else SUBMISSION_DIR / "technical_report.pdf"
    pdf_path = generate_technical_report_pdf(
        improvement_log_json=exp_dir / "improvement_log.json",
        ablation_json=exp_dir / "ablation_v0_vs_v5.json",
        output_pdf=out_pdf,
    )
    print(f"OK generated 1-page report: {pdf_path}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    ok, out = run_official_check_puzzle([Path(f) for f in args.files])
    print(out)
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Autonomous Self-Improving News Crossword Engine")
    sub = p.add_subparsers(dest="command", required=True)

    fn = sub.add_parser("fetch-news", help="Fetch and cache verified Guardian news corpora")
    fn.add_argument("--dates", nargs="+", required=True, help="YYYY-MM-DD dates (UTC)")
    fn.add_argument("--per-topic", type=int, default=8)
    fn.add_argument("--force", action="store_true")
    fn.set_defaults(func=_cmd_fetch_news)

    tr = sub.add_parser("train", help="Run autonomous multi-round self-improvement loop")
    tr.add_argument("--rounds", type=int, default=5)
    tr.add_argument("--dates", nargs="+", required=True, help="Distinct YYYY-MM-DD training dates")
    tr.add_argument("--run-id", default="")
    tr.set_defaults(func=_cmd_train)

    ev = sub.add_parser("evaluate", help="Run frozen V5 vs baseline V0 on 3 unseen dates")
    ev.add_argument("--run-id", required=True)
    ev.add_argument("--train-dates", nargs="+", required=True)
    ev.add_argument("--final-dates", nargs="+", required=True, help="Exactly 3 unseen YYYY-MM-DD dates")
    ev.add_argument("--baseline-state", default="")
    ev.add_argument("--learned-state", default="")
    ev.add_argument("--repeats", type=int, default=2, help="Independent player passes per puzzle (1-5)")
    ev.set_defaults(func=_cmd_evaluate)

    rp = sub.add_parser("report", help="Generate 1-page technical_report.pdf from experiment JSONs")
    rp.add_argument("--run-id", required=True)
    rp.add_argument("--output", default="")
    rp.set_defaults(func=_cmd_report)

    va = sub.add_parser("validate", help="Run unmodified official check_puzzle.py")
    va.add_argument("files", nargs="+")
    va.set_defaults(func=_cmd_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
