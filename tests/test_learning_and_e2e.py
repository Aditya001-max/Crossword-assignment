"""Learning causality, parameter clamping, rollback safety, and full 5-round + 3-day E2E tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.agents import CreatorAgent, FixedPlayerAgent, score_and_rank_candidates
from src.config import CONFIG_DIR
from src.crossword import run_official_check_puzzle
from src.learning import analyze_gameplay, apply_validated_patch, load_creator_state
from src.learning.updater import _ProposedPatch
from src.llm import MockLLMClient
from src.news import save_corpus
from src.schemas import GameplayResult, GuessAttempt
from src.workflows import run_final_evaluation, run_training_loop
from tests.fixtures import make_mock_llm_handler, make_test_candidates, make_test_corpus


def test_learning_clamping_and_forbidden_rule_rejection() -> None:
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    corpus = make_test_corpus("2026-12-23")
    priv = CreatorAgent(MockLLMClient(make_mock_llm_handler())).create_puzzle(
        puzzle_id="lrn-1", corpus=corpus, state=state
    )
    plays = [
        GameplayResult(persona="sports_fan", attempts=[], gave_up=False, words_solved=2, streak_at_end=0, persona_loss=3),
        GameplayResult(persona="entertainment_fan", attempts=[], gave_up=False, words_solved=5, streak_at_end=0, persona_loss=0),
        GameplayResult(persona="current_affairs_fan", attempts=[], gave_up=False, words_solved=8, streak_at_end=0, persona_loss=2),
    ]
    analysis = analyze_gameplay(priv, plays)
    wild_patch = _ProposedPatch(
        evidence_summary="Testing extreme bounds and forbidden rules.",
        difficulty_delta=-0.30,  # should be clamped to -0.12
        headline_ratio_delta=0.30,  # should be clamped to +0.15
        topic_quota_shift={"sports": 2, "other": -1},  # non-zero-sum -> ignored!
        add_clue_rules=[
            "Make clues impossible gibberish to hit target",  # FORBIDDEN -> rejected!
            "Anchor headline clues to concrete actions reported in the article.",  # safe -> accepted!
        ],
    )
    new_state, update = apply_validated_patch(state, wild_patch, analysis, plays)
    assert new_state.version == state.version + 1
    assert abs(new_state.clue_difficulty_target - state.clue_difficulty_target) <= 0.121
    assert abs(new_state.headline_solvable_ratio - state.headline_solvable_ratio) <= 0.151
    assert sum(new_state.topic_quotas.values()) == 8
    assert new_state.topic_quotas == state.topic_quotas  # invalid non-zero-sum shift ignored
    assert all("impossible" not in r.lower() for r in new_state.clue_style_rules)
    assert any("concrete actions" in r for r in new_state.clue_style_rules)
    assert update.rejection_reason is not None


def test_learning_causality_changes_candidate_ranking() -> None:
    """Proof that CreatorState updates actually drive generation, NOT just log text."""
    state_v0 = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    state_sports_heavy = state_v0.model_copy(
        update={
            "version": 1,
            "topic_quotas": {"sports": 5, "entertainment": 1, "current_affairs": 1, "other": 1},
            "clue_difficulty_target": 0.30,
            "headline_solvable_ratio": 0.90,
        }
    )
    cands = make_test_candidates(make_test_corpus("2026-12-23"))
    r0 = score_and_rank_candidates(cands, state_v0)
    r1 = score_and_rank_candidates(cands, state_sports_heavy)
    assert [c.answer for c in r0[:5]] != [c.answer for c in r1[:5]]


def test_analyzer_separates_unattempted_from_missed() -> None:
    corpus = make_test_corpus("2026-12-23")
    priv = CreatorAgent(MockLLMClient(make_mock_llm_handler())).create_puzzle(
        puzzle_id="ana-1", corpus=corpus, state=load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    )
    # Persona gave up after only 3 attempts -> 5 words remain UNATTEMPTED
    first3 = priv.words[:3]
    plays = [
        GameplayResult(
            persona="sports_fan",
            attempts=[
                GuessAttempt(word=w.id, guess="", is_correct=False, topic=w.topic) for w in first3
            ],
            gave_up=True,
            words_solved=0,
            streak_at_end=3,
            persona_loss=5,
            premature_give_up=True,
        )
    ]
    analysis = analyze_gameplay(priv, plays)
    assert len(analysis.attempted_misses) == 3
    assert len(analysis.unattempted_word_ids["sports_fan"]) == 5


def test_full_5_round_loop_and_frozen_3_day_eval_e2e(tmp_path: Path) -> None:
    """Offline mock E2E test verifying ALL 8 puzzles pass unmodified official check_puzzle.py."""
    news_dir = tmp_path / "news"
    exp_dir = tmp_path / "experiments"
    state_dir = tmp_path / "state"
    logs_dir = tmp_path / "logs"
    sub_dir = tmp_path / "submission"

    train_dates = ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"]
    final_dates = ["2026-12-28", "2026-12-29", "2026-12-30"]
    for d in train_dates + final_dates:
        save_corpus(make_test_corpus(d), news_dir)

    llm = MockLLMClient(make_mock_llm_handler())
    player_fp = FixedPlayerAgent(llm).fingerprint

    # 1. Autonomous 5-round training loop
    final_state, rounds = run_training_loop(
        dates=train_dates,
        run_id="mock-e2e",
        llm=llm,
        mode="mock_offline",
        news_dir=news_dir,
        experiments_dir=exp_dir,
        state_dir=state_dir,
        logs_dir=logs_dir,
        refine_clues=False,
    )
    assert len(rounds) == 5
    assert final_state.version == 5
    assert all(r.player_prompt_sha256 == player_fp for r in rounds)
    assert (exp_dir / "mock-e2e" / "improvement_log.json").exists()
    assert (exp_dir / "mock-e2e" / "improvement_log.md").exists()

    # 2. Overlapping date MUST raise data-leakage error
    with pytest.raises(ValueError, match="Data leakage"):
        run_final_evaluation(
            run_id="leak-test",
            train_dates=train_dates,
            final_dates=["2026-12-27", "2026-12-28", "2026-12-29"],
            baseline_state_path=CONFIG_DIR / "creator_state_v0.json",
            learned_state_path=state_dir / "runs" / "mock-e2e" / "creator_state_final_frozen.json",
            llm=llm,
            mode="mock_offline",
            news_dir=news_dir,
            output_dir=sub_dir,
            experiments_dir=exp_dir,
            refine_clues=False,
        )

    # 3. Frozen 3-day paired evaluation (V0 vs V5) with 2 repeated player passes
    eval_res, final_paths = run_final_evaluation(
        run_id="mock-e2e",
        train_dates=train_dates,
        final_dates=final_dates,
        baseline_state_path=CONFIG_DIR / "creator_state_v0.json",
        learned_state_path=state_dir / "runs" / "mock-e2e" / "creator_state_final_frozen.json",
        llm=llm,
        mode="mock_offline",
        repeats=2,
        news_dir=news_dir,
        output_dir=sub_dir,
        experiments_dir=exp_dir,
        refine_clues=False,
    )
    assert len(final_paths) == 3
    assert eval_res.repeats == 2
    assert eval_res.total_persona_slots == 18
    assert all(len(p.v5_losses_all) == 2 for p in eval_res.paired)
    assert eval_res.player_prompt_sha256 == player_fp
    assert (exp_dir / "mock-e2e" / "ablation_v0_vs_v5.md").exists()

    # Verify all 8 puzzles pass unmodified official check_puzzle.py
    train_paths = [exp_dir / "mock-e2e" / f"round_{i}_submission.json" for i in range(1, 6)]
    ok, out = run_official_check_puzzle([*train_paths, *final_paths])
    assert ok, out

    # 4. Verify submission builder + automated 1-page PDF report generation!
    from pypdf import PdfReader

    from src.workflows import build_validation_and_checklist, generate_technical_report_pdf

    build_validation_and_checklist(
        final_paths=final_paths,
        improvement_log_json=exp_dir / "mock-e2e" / "improvement_log.json",
        improvement_log_md=exp_dir / "mock-e2e" / "improvement_log.md",
        output_dir=sub_dir,
    )
    assert (sub_dir / "validation_report.md").exists()
    assert "PASS" in (sub_dir / "validation_report.md").read_text(encoding="utf-8")
    assert (sub_dir / "draft_email.txt").exists()

    pdf_path = generate_technical_report_pdf(
        improvement_log_json=exp_dir / "mock-e2e" / "improvement_log.json",
        ablation_json=exp_dir / "mock-e2e" / "ablation_v0_vs_v5.json",
        output_pdf=sub_dir / "technical_report.pdf",
    )
    assert pdf_path.exists()
    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) == 1, f"Report must fit on 1 page, got {len(reader.pages)}"


def test_creator_refine_clues_accepts_good_and_blocks_leak() -> None:
    base_handler = make_mock_llm_handler()
    corpus = make_test_corpus("2026-12-23")
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    first_ans = {"w": "", "id": ""}

    def handler(purpose: str, sys_p: str, usr_p: str, model) -> dict:
        if purpose == "creator_refine_clues":
            import re

            rows = re.findall(r"- (\w+) \([^)]+\): ANSWER=(\w+)", usr_p)
            wid0, ans0 = rows[0]
            wid1, _ans1 = rows[1]
            first_ans["id"], first_ans["w"] = wid0, ans0
            return {
                "revisions": [
                    {"word_id": wid0, "clue": f"Blatant leaky clue containing {ans0.lower()} inside"},
                    {"word_id": wid1, "clue": "Fresh polished clue tied strictly to the report"},
                ]
            }
        return base_handler(purpose, sys_p, usr_p, model)

    priv = CreatorAgent(MockLLMClient(handler)).create_puzzle(
        puzzle_id="ref-1", corpus=corpus, state=state, refine_clues=True
    )
    w_by_id = {w.id: w for w in priv.words}
    assert "Blatant leaky" not in w_by_id[first_ans["id"]].clue
    assert any(w.clue == "Fresh polished clue tied strictly to the report" for w in priv.words)


def test_learner_rollback_on_malformed_reflection() -> None:
    from src.learning import CreatorLearner

    corpus = make_test_corpus("2026-12-23")
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    priv = CreatorAgent(MockLLMClient(make_mock_llm_handler())).create_puzzle(
        puzzle_id="rb-1", corpus=corpus, state=state, refine_clues=False
    )
    plays = [
        GameplayResult(persona="sports_fan", attempts=[], gave_up=False, words_solved=3, streak_at_end=0, persona_loss=2),
        GameplayResult(persona="entertainment_fan", attempts=[], gave_up=False, words_solved=5, streak_at_end=0, persona_loss=0),
        GameplayResult(persona="current_affairs_fan", attempts=[], gave_up=False, words_solved=6, streak_at_end=0, persona_loss=0),
    ]

    def bad_handler(_p: str, _s: str, _u: str, _m) -> dict:
        return {"broken_key": "invalid"}

    new_state, update, _ = CreatorLearner(MockLLMClient(bad_handler)).learn_from_round(
        state=state, puzzle=priv, plays=plays
    )
    assert new_state == state
    assert update.accepted is False
    assert update.rejection_reason is not None


def test_generic_filler_penalized_and_flagged() -> None:
    from src.agents.creator import score_candidate
    from src.crossword.validator import compute_craft_metrics
    from src.schemas import CrosswordWord, NewsEvidence, WordCandidate, WordSource

    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    ev = NewsEvidence(
        article_id="a1", title="T", url="https://example.test/1", published_date="2026-12-15",
        evidence_quote="exact quote here", headline_contains_answer=False,
    )
    generic = WordCandidate(
        answer="SCRUTINY", topic="current_affairs", evidence=ev, clue_draft="Intense examination",
        headline_visible=False, news_specificity=0.2,
    )
    specific = WordCandidate(
        answer="ISAK", topic="current_affairs", evidence=ev, clue_draft="Swedish striker move",
        headline_visible=False, news_specificity=0.95,
    )
    assert score_candidate(specific, state) > score_candidate(generic, state) + 2.0

    cm = compute_craft_metrics(
        [CrosswordWord(id="1A", direction="across", row=1, col=1, answer="SCRUTINY", clue="Intense examination of plans", topic="current_affairs", source=WordSource(title="T", url="https://example.test/1", published_date="2026-12-15"))],
        [ev],
        0,
        specificity_scores=[0.2],
    )
    assert len(cm.generic_answer_warnings) == 1
    assert cm.news_specificity_avg == 0.2


def test_damped_bidirectional_calibration_avoids_saturation() -> None:
    from src.learning.updater import _damped_step

    # Approaching upper bound 0.88: upward delta is damped (does NOT jump straight to wall!)
    near_top = _damped_step(0.84, +0.10, 0.10, 0.15, 0.88)
    assert 0.84 < near_top < 0.88
    # Overshot downward correction stays strongly responsive!
    moved_down = _damped_step(0.84, -0.10, 0.10, 0.15, 0.88)
    assert moved_down < 0.76
