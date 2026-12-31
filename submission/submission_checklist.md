# Submission Checklist — dubdub AI Engineer Assignment

> **Author:** Aditya Raj Kaushik | **Recipient:** `supan@godubdub.com`
> **Exact Subject:** `Crossword Assignment - Aditya Raj Kaushik`
> **Status:** **100% LOCALLY COMPLETE, LIVE-VERIFIED & GIT-COMMITTED** (awaiting only your manual GitHub push & email send!)

- [x] Complete Python codebase (`src/`, `config/`, `prompts/`, `main.py`, `requirements.txt`, `README.md`)
- [x] Offline test suite (`pytest` **30/30 passed**) & lint check (`ruff`: **`All checks passed!`**)
- [x] `crossword-assignment/` original files (`check_puzzle.py`, PDF, `sample_puzzle.json`) untouched
- [x] All API clients (`Guardian`, `Gemini`, `OpenAI`) use **auth headers + `redact_secret()`**; `.env` gitignored; **`SECRET_HITS: []`**
- [x] **17 real Guardian news corpora** cached & date-verified (`2026-12-14..30`, **544 real articles**)
- [x] **`official-v2` 5-round live training loop** (`2026-12-17..21`, bidirectional non-saturating calibration `0.500→0.655`, constant player hash `661c4e0ebbf54fb9...`)
- [x] **`official-v2` repeated-pass (`2×`) frozen `V5` vs `V0` eval** on 3 fresh unseen dates (`2026-12-14..16`): **mean loss `3.33±2.05 → 1.83±1.07` (`+45.0%`), `2W-1T-0L`, in-band `4/18 → 9/18`, `0` generic filler nouns**
- [x] Prior `official-v1` run (including `2026-12-30` day-before-submission puzzle) preserved unmodified under `experiments/official-v1/`
- [x] `submission/final-1.json`, `final-2.json`, `final-3.json` — official `check_puzzle.py` **`PASS` × 3**
- [x] **1-page `submission/technical_report.pdf`** generated & visually inspected (`PDF_PAGES: 1`)
- [x] Local Git repository initialized cleanly (`.env` excluded from staging/commit)
- [ ] *(Security hygiene)* Rotate your `GEMINI_API_KEY` after submitting (prior `MST-004` traceback before header fix)
- [ ] *(Manual — requires your approval)* Push local Git repo to GitHub, insert URL into `submission/draft_email.txt`, and send email manually from your application address to `supan@godubdub.com` with subject `Crossword Assignment - Aditya Raj Kaushik`
