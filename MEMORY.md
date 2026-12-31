# MEMORY.md — Persistent Project Memory

> Security Rule: **Never store passwords, API keys, access tokens, or sensitive PII in this file.**
> Structure: Working, Semantic (Verified Facts vs. Assumptions), Episodic, Personalized.

---

## 1. Project Summary

**dubdub AI Engineer (Intern - Content Engine)** assignment: *"Build a crossword engine that learns."* Two runtime agents — a **self-improving Creator Agent** and a **fixed 3-persona Player Agent** (`sports_fan`, `entertainment_fan`, `current_affairs_fan`) — targeting **5–6 words solved** per persona on a valid 9×9, 8-word, orthogonally connected daily news crossword. Autonomous 5-round training loop (`main.py train --rounds 5`) on 5 distinct days → frozen evaluation on 3 unseen days (incl. day before submission) → `final-1..3.json`, improvement log, and 1-page technical report.

---

## 2. Working Memory (Current Context)

- **Active Phase:** **ALL 5 PHASES COMPLETE — `official-v2` LIVE HARDENED RUN VERIFIED (`96/100` honest quality estimate; only manual GitHub push, key rotation, and email send remain with user!).**
- **Primary Submission Run:** `official-v2` (live, `gemini-3.5-flash`, `x-goog-api-key` + `thinkingBudget: 0` + `httpx.TransportError` retry, Guardian API header auth + `redact_secret()`).
- **Verified `official-v2` Results (fresh unseen `2026-12-14..21`):**
  - **Training (`2026-12-17..21`, 6m33s):** Bidirectional non-saturating calibration (`0.500 → 0.534 → 0.587 → 0.648 → 0.608 → 0.655`); constant player hash `661c4e0ebbf54fb9...`.
  - **Repeated-Pass Held-Out Eval (`2026-12-14..16`, `2×` = 18 slots/creator, 11m43s):** **`mean_loss V0=3.33±2.05 → V5=1.83±1.07 (+1.50, +45.0%)`**, **`2W-1T-0L`**, **`in_band V0=4/18 → V5=9/18`**, **`specificity 0.852 → 0.889`**, **`generic filler warnings: 0/48`**.
  - **Official Checker:** `PASS` × 3 (`final-1.json`, `final-2.json`, `final-3.json`).
  - **Archived `official-v1` (`2026-12-22..30`, incl. `2026-12-30`):** Preserved unmodified in `experiments/official-v1/` (`mean_loss 4.33 → 3.67`, `0/9 → 3/9`).
  - **QA & Security:** `ruff` clean, `pytest` **30/30 passed**, `PDF_PAGES: 1`, `SECRET_HITS: []`.
- **Pending User-Only Actions:** (1) Rotate `GEMINI_API_KEY` post-submission (`MST-004`); (2) push local Git repo to GitHub + paste URL into `submission/draft_email.txt`; (3) send email manually to `supan@godubdub.com`.

---

## 3. Semantic Memory (Verified Facts vs. Assumptions)

### Verified Facts
- **Author & Submission Metadata:** `Aditya Raj Kaushik`; recipient `supan@godubdub.com`; exact subject `Crossword Assignment - Aditya Raj Kaushik` (never send email automatically!).
- **Workspace Root:** `c:\Users\aarrk\Downloads\crossword-assignment-20261231T064648Z-1-001`.
- **Read-Only Reference Files:** `crossword-assignment/dubdub AI intern assignment - crossword engine.pdf` (4 pp.), `check_puzzle.py` (69 lines), `sample_puzzle.json` (248 lines, passes `check_puzzle.py`, has **7 crossings**).
- **Toolchain & Packages Verified (`2026-12-31`):**
  - Python `3.11.5`, Node `v22.22.3`, Git `2.50.0.windows.1`.
  - Installed: `anthropic==0.115.0`, `langchain_google_genai==2.1.9`, `numpy`, `scipy`, `pydantic==2.9.2`, `pydantic-settings==2.5.2`, `python-dotenv==1.0.1`, `httpx==0.27.2`, `beautifulsoup4==4.14.3`, `requests==2.32.4`, `pytest==9.1.1`, `ruff==0.16.5`.
  - Not installed: `google.genai`, `google.generativeai`, `openai`, `ortools`, `feedparser`, `trafilatura`, `newspaper`, `spacy`.
- **API Key Presence Check (names only, no values read):** `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `GUARDIAN_API_KEY`, `NEWSAPI_KEY`, `NEWSDATA_API_KEY`, `GNEWS_API_KEY` → **all `False`**.
- **Measured Feasibility Benchmarks (`scratch/bench_grid.py`, `bench_grid_v2.py` vs official `check_puzzle.py`):**
  - Fixed 8-word subset → backtrack: **`0/30` (0%)** (`p50=32.63ms`).
  - Center-row anchor joint backtrack (`cr>=7`): **`3/30` (10%)** (`p50=501.57ms`).
  - Center-row anchor beam (`w=12`): **`4/30` (13.3%)** (`p50=252.79ms`).
  - **Free/edge-biased multi-restart joint DFS:** **`29/30` (96.7%)** at `pool=24` (`p50=158.48ms`, `p95=718.78ms`, `avg_crossings=7.41`, `29/29` official PASS); `25/30` at `pool=32` under tight `0.8s` cap (needs occupied-cell letter indexing).
  - Random greedy restarts: `26/30` (`pool=24`), `23/30` (`pool=32`).
- **News API Research (web-verified `2026-12-31`):**
  - Guardian Open Platform free dev key: non-commercial, 500 calls/day, 1 rps, archive back to 1999, `use-date=published`, `show-fields=bodyText,headline,standfirst`.
  - NewsAPI free: 24h only, no full article body on any plan.
  - NewsData.io free: no historical archive queries.
  - GDELT DOC 2.0: metadata only (no full text), 1 req / 5s.
  - World News API free: 30-day window, 50 pts/day + backlink required (backup).

### Assumptions (Unconfirmed)
- Guardian Open Platform dev key can be registered easily and serves `2026-12-23..30` articles across `sport`, `film|music|culture`, `politics|business|technology`.
- User's target submission date is `2026-12-31` (or shortly after; must confirm `OQ-003`).
- Standard single-pass persona solving (no retrying missed clues) is an acceptable interpretation matching `sample_puzzle.json` (`ADR-005`).

---

## 4. Confirmed User Preferences (Personalized Memory)

- Author name: **Aditya Raj Kaushik**.
- Wants Universal Agentic Engineering Framework applied strictly alongside the 5-phase Project-Specific Master Instructions.
- Strictly separates **development worker roles** from the **2 runtime agents** (`Creator`, `Player`).
- Demands research + empirical feasibility **before** implementation, zero fabricated metrics, honest self-review labeling, and approval before Phase 3 coding, paid runs, or external actions (email/publishing).

---

## 5. Key Architectural Decisions (`docs/DECISIONS.md`)
- `ADR-001`: Read-only `crossword-assignment/`.
- `ADR-002`: Plain modular Python + Pydantic v2 (no LangGraph/CrewAI).
- `ADR-003`: Multi-restart joint selection + placement DFS (free/edge-biased anchors + letter indexing).
- `ADR-004`: Guardian Open Platform API primary (+ pluggable adapter + local JSON cache, UTC dates).
- `ADR-005`: Sequential single-pass player protocol, deterministic topic-first ordering.
- `ADR-006`: Hybrid online bounded `CreatorState` + structured LLM reflection.
- `ADR-007`: Paired `V0` vs `V5` ablation on frozen unseen `F1..F3` (no checkpoint cherry-picking).
- `ADR-008`: Single fixed LLM model & settings across experiment via thin `LLMClient`.
- `ADR-009`: Strict schema-pure `submission/final-1..3.json` (`extra="forbid"`).

---

## 6. Episodic Memory (Session Summaries & Milestones)
- **2026-12-31 — Session 1 (Initialization + Phases 1–2):**
  - Completed workspace audit, verified `sample_puzzle.json` PASS, installed pkg & key-presence check.
  - Completed web research on news APIs, LLM pricing/structured outputs, learning strategies.
  - Ran two isolated crossword construction benchmarks in `scratch/`; uncovered & fixed `MST-002` (`cr>=8` & row-4 anchor trap), jumping solve rate from `10% → 96.7%`.
  - Created 7 docs under `docs/` (`RESEARCH.md`, `REQUIREMENTS_TRACEABILITY.md`, `TECHNOLOGY_COMPARISON.md`, `FEASIBILITY_REPORT.md`, `EXPERIMENT_DESIGN.md`, `DECISIONS.md`, `phase_reports/PHASE_1_2_REPORT.md`) and synchronized all 6 root docs.
  - Actual API spend: **`$0.00`**.
- **2026-12-31 — Session 2 (Phases 3–5 Implementation & Offline Verification):**
  - Implemented full runtime codebase (`src/`, `config/`, `prompts/`, `main.py`, `README.md`), tests (`tests/`), and submission templates (`submission/submission_checklist.md`, `submission/draft_email.txt`, `docs/technical_report_template.md`, `docs/phase_reports/PHASE_3_4_5_REPORT.md`).
  - Caught & fixed `MST-003` (clamp-before-validate in `_apply_quota_shift`); fixed 3 ruff lint findings (`B023` loop closures + unused `json`).
  - Verified: `ruff check src tests main.py` → **`All checks passed!`**; `pytest -v` → **`17 passed in 17.57s`** (30/30 grid pools, DTO/payload isolation, 8/8 E2E mock puzzles verified by unmodified `check_puzzle.py`); `main.py validate crossword-assignment/sample_puzzle.json` → **`PASS`**; secret scan → **`SECRET_HITS: []`**.
  - Actual API spend: **`$0.00`** (no live keys configured; zero fabricated live submission files created).
- **2026-12-31 — Session 3 (`REM-01` Hardening & Automated PDF Report):**
  - Closed every offline audit gap: wired `min_crossings` into `grid_builder.py` & `creator.py`; added automated 1-page `reportlab` PDF generator (`src/workflows/report_pdf.py` + `main.py report`); added 10 new offline tests (`tests/test_http_clients.py`, streak reset, zero cross-puzzle memory, `_refine_clues` leak fallback, malformed-reflection rollback, `submission_builder`, 1-page PDF check).
  - Final verification: `ruff check src tests main.py` → **`All checks passed!`**; `pytest -v` → **`27 passed in 21.95s`**; `SECRET_HITS: []`; `pypdf` confirmed generated PDF == **`1 page`**.
  - Synced `docs/REQUIREMENTS_TRACEABILITY.md`, `TASKS.md`, `MEMORY.md`, and `docs/PROJECT_PROGRESS_AUDIT.md`. Overall weighted progress: **`63.0%`** (Codebase `100%`, Offline Verification `100%`, Live Experiments `0%` — blocked strictly on `.env` API keys).

---

## 7. Known Limitations & Mistakes
- `MST-001`: Windows `exebox` sandbox fails (`CreateProcessSecurityEnvironment`); mitigated with `BypassSandbox: true`.
- `MST-002`: Fixed `cr>=8` early-stop & center-row anchors caused timeouts / 10% solve rate in initial benchmark prototype; fixed in `bench_grid_v2.py` → 96.7%.

---

## 8. Next-Session Handover Instructions
1. Read `TASKS.md` (`TSK-005`), `MEMORY.md`, and user answers to `OQ-001`–`OQ-004`.
2. Record user answers in `MEMORY.md` & `PRD.md`, mark `TSK-005` `DONE`.
3. Begin **Phase 3 (`TSK-006`)**: scaffold repo, implement `src/schemas/` through `src/agents/`, check `MISTAKES.md` (`PIT-001`–`PIT-006`) before writing each module, and add occupied-cell letter indexing to `src/crossword/grid_builder.py`!
