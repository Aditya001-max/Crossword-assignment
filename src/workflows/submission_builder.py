"""Build submission validation report, checklist, and draft email (never sends emails!)."""

from __future__ import annotations

import shutil
from pathlib import Path

from src.config import SUBMISSION_DIR
from src.crossword import run_official_check_puzzle


def build_validation_and_checklist(
    *,
    final_paths: list[Path],
    improvement_log_json: Path,
    improvement_log_md: Path,
    output_dir: Path = SUBMISSION_DIR,
    repo_url: str = "<INSERT_REPO_URL_AFTER_PUSH>",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(improvement_log_json, output_dir / "improvement_log.json")
    shutil.copy2(improvement_log_md, output_dir / "improvement_log.md")

    ok, out_txt = run_official_check_puzzle(final_paths)
    val_report = "\n".join([
        "# Official Validation Report",
        "",
        f"- **Official Checker Status:** **`{'PASS' if ok else 'FAIL'}`**",
        f"- **Files Checked:** {', '.join(f'`{p.name}`' for p in final_paths)}",
        "",
        "## Verbatim `check_puzzle.py` Output",
        "```text",
        out_txt,
        "```",
        "",
    ])
    (output_dir / "validation_report.md").write_text(val_report, encoding="utf-8")

    checklist = "\n".join([
        "# Submission Checklist — dubdub AI Engineer Assignment",
        "",
        "- [ ] Confirm `final-1.json`, `final-2.json`, `final-3.json` were generated from a **LIVE** run (NOT mock mode!).",
        "- [ ] Confirm one final puzzle uses **`submission_date - 1 day`** (UTC publication date convention).",
        "- [ ] Confirm all 3 files pass `python crossword-assignment/check_puzzle.py submission/final-*.json`.",
        "- [ ] Confirm `improvement_log.json` and `improvement_log.md` contain all 5 live training rounds with 0 manual edits.",
        "- [ ] Confirm `technical_report.pdf` (1 page) reflects real measured V0 vs V5 numbers & honest limitations.",
        "- [ ] Confirm no `.env`, API keys, or secrets exist anywhere in git history or `submission/`.",
        "- [ ] Push repository and insert URL into `draft_email.txt`.",
        "- [ ] Send email manually from application address to `supan@godubdub.com` with subject `Crossword Assignment - Aditya Raj Kaushik`.",
        "",
    ])
    (output_dir / "submission_checklist.md").write_text(checklist, encoding="utf-8")

    draft_email = "\n".join([
        "To: supan@godubdub.com",
        "Subject: Crossword Assignment - Aditya Raj Kaushik",
        "",
        "Hi Supan,",
        "",
        "Please find my submission for the AI Engineer (Intern - Content Engine) crossword assignment:",
        "",
        f"1. Repository (with reproducible setup & run steps): {repo_url}",
        "2. Final 3 unseen puzzles (attached, all passing check_puzzle.py): final-1.json, final-2.json, final-3.json",
        "3. Automated 5-round improvement log (attached): improvement_log.json / improvement_log.md",
        "4. One-page technical report (attached): technical_report.pdf",
        "",
        "Best regards,",
        "Aditya Raj Kaushik",
        "",
    ])
    (output_dir / "draft_email.txt").write_text(draft_email, encoding="utf-8")
