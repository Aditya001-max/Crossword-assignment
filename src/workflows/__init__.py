"""Workflow orchestration package (training loop, frozen evaluation, submission kit)."""

from src.workflows.final_eval import render_ablation_md, run_final_evaluation
from src.workflows.report_pdf import generate_technical_report_pdf
from src.workflows.submission_builder import build_validation_and_checklist
from src.workflows.train_loop import render_improvement_log_md, run_training_loop

__all__ = [
    "build_validation_and_checklist",
    "generate_technical_report_pdf",
    "render_ablation_md",
    "render_improvement_log_md",
    "run_final_evaluation",
    "run_training_loop",
]
