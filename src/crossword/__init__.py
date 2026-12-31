"""Crossword construction, numbering, validation, and craft audit package."""

from src.crossword.grid_builder import build_crossword_grid, compute_official_numbering
from src.crossword.validator import (
    check_submission_with_official,
    clue_leaks_answer,
    compute_craft_metrics,
    run_official_check_puzzle,
    validate_submission_dict,
)

__all__ = [
    "build_crossword_grid",
    "check_submission_with_official",
    "clue_leaks_answer",
    "compute_craft_metrics",
    "compute_official_numbering",
    "run_official_check_puzzle",
    "validate_submission_dict",
]
