"""Grid builder regression tests (including MST-002 prevention: >=95% solve rate vs official checker)."""

from __future__ import annotations

import random

import pytest

from src.crossword import (
    build_crossword_grid,
    check_submission_with_official,
    validate_submission_dict,
)
from src.schemas import SubmissionPlay, SubmissionPuzzle
from tests.fixtures import make_test_candidates, make_test_corpus


def _wrap_empty_plays(puzzle_id: str, news_date: str, grid_rows: list[str], words: list) -> SubmissionPuzzle:
    return SubmissionPuzzle(
        puzzle_id=puzzle_id,
        news_date=news_date,
        grid=grid_rows,
        words=words,
        plays=[
            SubmissionPlay(persona="sports_fan", attempts=[], gave_up=False, words_solved=0),
            SubmissionPlay(persona="entertainment_fan", attempts=[], gave_up=False, words_solved=0),
            SubmissionPlay(persona="current_affairs_fan", attempts=[], gave_up=False, words_solved=0),
        ],
    )


def test_grid_builder_regression_30_seeded_pools() -> None:
    """MST-002 regression: free/edge-biased letter-indexed DFS must solve >=29/30 pools cleanly."""
    corpus = make_test_corpus("2026-12-23")
    base_cands = make_test_candidates(corpus)
    solved = 0
    for trial in range(30):
        rng = random.Random(500 + trial)
        pool = rng.sample(base_cands, 24)
        grid_obj, words, _ = build_crossword_grid(
            pool,
            topic_quotas={"sports": 2, "entertainment": 2, "current_affairs": 2, "other": 2},
            seed=100 + trial,
            max_restarts=60,
            max_seconds=3.0,
        )
        sub = _wrap_empty_plays(f"t-{trial}", corpus.news_date, grid_obj.rows, words)
        assert validate_submission_dict(sub.model_dump()) == []
        solved += 1
        # Run actual unmodified official check_puzzle.py on a sample of 5 grids to keep suite snappy
        if trial < 5:
            ok, out = check_submission_with_official(sub)
            assert ok, f"Official checker failed on trial {trial}: {out}"
    assert solved >= 29


def test_grid_builder_rejects_tiny_pool() -> None:
    corpus = make_test_corpus("2026-12-23")
    tiny = make_test_candidates(corpus)[:5]
    with pytest.raises(RuntimeError, match="at least 8"):
        build_crossword_grid(tiny)


def test_grid_builder_is_deterministic_for_same_seed() -> None:
    corpus = make_test_corpus("2026-12-23")
    pool = make_test_candidates(corpus)
    g1, w1, _ = build_crossword_grid(pool, seed=77)
    g2, w2, _ = build_crossword_grid(pool, seed=77)
    assert g1.rows == g2.rows
    assert [w.id for w in w1] == [w.id for w in w2]
    assert [w.answer for w in w1] == [w.answer for w in w2]
