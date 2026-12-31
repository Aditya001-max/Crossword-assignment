"""Trusted scoring, isolation DTO builders, and evaluation metrics."""

from src.evaluation.metrics import build_evaluation_result, summarize_round_losses
from src.evaluation.scorer import (
    TrustedScorer,
    build_persona_news_view,
    build_public_puzzle,
    compute_persona_loss,
    compute_total_loss,
    to_submission_puzzle,
)

__all__ = [
    "TrustedScorer",
    "build_evaluation_result",
    "build_persona_news_view",
    "build_public_puzzle",
    "compute_persona_loss",
    "compute_total_loss",
    "summarize_round_losses",
    "to_submission_puzzle",
]
