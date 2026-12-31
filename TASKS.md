# TASKS.md — Phase 1–5 Implementation Plan & Task Tracker

> Lifecycle: `BACKLOG → READY → IN_PROGRESS → REVIEW → TESTING → DONE` (plus `BLOCKED`, `FAILED`)
> Rule: A task may **never** move to `DONE` without recorded verification evidence.
> Current Gate: **Phase 1 & 2 COMPLETE — Awaiting User Approval + `OQ-001`–`OQ-004` before starting Phase 3 (`TSK-006`).**

---

## Milestones

- **Phase 1 (M1) — Deep Research & Feasibility:** Complete (`docs/RESEARCH.md`, `REQUIREMENTS_TRACEABILITY.md`, `TECHNOLOGY_COMPARISON.md`, `FEASIBILITY_REPORT.md`, `EXPERIMENT_DESIGN.md`, `DECISIONS.md`).
- **Phase 2 (M2) — Architecture & Planning:** Complete (`ARCHITECTURE.md` w/ 8 Mermaid diagrams + 19 typed contracts, synchronized root docs, `PHASE_1_2_REPORT.md`).
- **Phase 3 (M3) — Core System Implementation:** Environment, schemas, news pipeline, grid builder, validator, Creator V0, fixed Player, leakage tests, E2E mock run.
- **Phase 4 (M4) — Autonomous Learning & Training:** Gameplay analyzer, bounded updater, causality proof, one-command official 5-round run, improvement log.
- **Phase 5 (M5) — Held-Out Evaluation & Submission:** Frozen `V5` vs `V0` on unseen `F1..F3` (incl. day before submission), official checker verification, `technical_report.pdf`, `README.md`, `submission/` package, draft email.

---

## Task Register

| ID | Phase | Req IDs | Description | Dev Role | Deps | Files to Create/Modify | Complexity | Status | Verification Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **TSK-001** | P1 | All | Inspect workspace, PDF spec, `check_puzzle.py`, `sample_puzzle.json`, toolchain, installed pkgs, API key flags | Main + Research | — | None (read-only) | S | `DONE` | `sample_puzzle.json` PASS; Python 3.11.5; `anthropic`, `langchain_google_genai`, `numpy`, `scipy`, `pydantic`, `httpx`, `bs4`, `pytest`, `ruff` present; 0/8 API keys set |
| **TSK-002** | P1 | All | Create 6 foundational root docs (`AGENTS.md`, `PRD.md`, `ARCHITECTURE.md`, `TASKS.md`, `MEMORY.md`, `MISTAKES.md`) | Mem/Docs | TSK-001 | Root `*.md` | M | `DONE` | All 6 files created & verified non-empty at root |
| **TSK-003** | P1 | FR-001..015, NFR-001..009 | Web research (news APIs, LLM pricing/structured outputs, learning methods) + isolated grid construction benchmarks (`bench_grid.py`, `bench_grid_v2.py`) | Research + Crossword Alg + News Intel + Eval | TSK-001 | Scratch prototypes + `docs/RESEARCH.md`, `TECHNOLOGY_COMPARISON.md`, `FEASIBILITY_REPORT.md`, `EXPERIMENT_DESIGN.md`, `REQUIREMENTS_TRACEABILITY.md`, `DECISIONS.md` | L | `DONE` | Benchmark verified vs unmodified `check_puzzle.py`: A=`0/30`, B=`3/30`, C=`4/30`, **D=`29/30` (96.7%, 158ms median)** |
| **TSK-004** | P2 | All | Expand `ARCHITECTURE.md` (8 Mermaid diagrams + 19 typed contracts + layout), sync `AGENTS.md`, `PRD.md`, `TASKS.md`, `MEMORY.md`, `MISTAKES.md`, write `docs/phase_reports/PHASE_1_2_REPORT.md` | Arch + Mem/Docs + Reviewer (self) | TSK-003 | Root docs + `docs/phase_reports/PHASE_1_2_REPORT.md` | M | `DONE` | Self-review complete; verified all 13 docs present & consistent |
| **TSK-005** | Gate | OQ-001..004 | Plan approved; `.env` keys (`GUARDIAN_API_KEY`, `GEMINI_API_KEY`), model (`gemini-3.5-flash`), and 8 UTC dates confirmed | Main + User | TSK-004 | `.env` (gitignored) | S | `DONE` | Verified `HAS_GUARDIAN=True`, `HAS_GEMINI=True`, `.env.example` sanitized |
| **TSK-006** | P3 | NFR-004, NFR-007, NFR-008 | Scaffold `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `config/`, `prompts/`, `main.py` | DevOps + Arch | TSK-005 | Scaffold files | S | `DONE` | All files present & `ruff` clean |
| **TSK-007** | P3 | FR-006, NFR-001, NFR-005, NFR-006 | `src/schemas/`, `src/config.py`, `src/llm.py` (`x-goog-api-key` header fix `MST-004`, `thinkingBudget: 0`, retry/repair/spend cap) | Arch + AI/ML | TSK-006 | `src/schemas/`, `src/llm.py` | M | `DONE` | HTTP mocks + **live `gemini-3.5-flash` verified** |
| **TSK-008** | P3 | FR-001, FR-002, NFR-003 | `src/news/` (`GuardianNewsClient`, sanitizer, injection delimiters, UTC date check, dedup, cache) | News Intel + Sec | TSK-007 | `src/news/`, `data/news/*.json` | M | `DONE` | **9/9 days × 32 verified Guardian articles = 288 real articles** cached (`2026-12-22..30`) |
| **TSK-009** | P3 | FR-004, FR-005, FR-006, NFR-002 | `src/crossword/` (letter-indexed joint DFS w/ `min_crossings` wired + validator + craft audit) | Crossword Alg + QA | TSK-007 | `src/crossword/` | L | `DONE` | `30/30` pools + all live puzzles PASS unmodified `check_puzzle.py` |
| **TSK-010** | P3 | FR-003, FR-005, FR-013 | `src/agents/creator.py` (evidence check, state-guided scoring, `min_crossings`, `_refine_clues` leak fallback) | AI/ML + News Intel | TSK-008, TSK-009 | `src/agents/creator.py` | M | `DONE` | Verified offline + live (clever real clues across all 8 days!) |
| **TSK-011** | P3 | FR-007, FR-008, NFR-001, NFR-003 | `src/agents/player.py` (DTO firewall, streak reset, zero cross-puzzle memory, SHA-256 fingerprint) + `scorer.py` | AI/ML + Sec + QA | TSK-007, TSK-009 | `src/agents/player.py` | M | `DONE` | Verified offline + constant live hash `661c4e0ebbf54fb9...` |
| **TSK-012** | P3 | FR-006, NFR-002 | Offline suite (`27/27`) + **1-day live smoke test (`2026-12-22`)** | QA + Main | TSK-010, TSK-011 | `tests/` | M | `DONE` | Smoke `2026-12-22` PASS (`6, 7, 7`, 0 retries, 72.9s); `27 passed`, `ruff` clean |
| **TSK-013** | P4 | FR-009, FR-010, FR-014 | `src/learning/` (`analyzer`, `updater`, `state_store`) + clamping/rollback/causality tests | AI/ML + QA | TSK-012 | `src/learning/` | M | `DONE` | `MST-003` fixed + rollback + causality tests PASS |
| **TSK-014** | P4 | FR-009, FR-010, NFR-005 | `src/workflows/train_loop.py` + `improvement_log.json/.md` + offline 5-round E2E | Main + QA | TSK-013 | `src/workflows/train_loop.py` | M | `DONE` | One-command runner verified offline + live |
| **TSK-015** | P4 | FR-009, FR-010, NFR-001 | **Official LIVE 5-round autonomous training run (`official-v1`, `2026-12-23..27`)** | Main + Eval | TSK-014 | `experiments/official-v1/`, `state/`, `logs/` | M | `DONE` | Exit `0` in 6m36s (`v0→v5`, constant hash `661c4e0ebbf54fb9...`, 5/5 valid) |
| **TSK-016** | P5 | FR-011, FR-012, FR-006 | **Frozen `V5` vs `V0` live eval (`2026-12-28..30`, incl. `submit - 1`)** + `submission/final-1..3.json` | Main + Eval + QA | TSK-015 | `submission/final-1..3.json`, `ablation_v0_vs_v5.*` | M | `DONE` | **`V0` mean_loss `4.33` → `V5` `3.67` (`+15.4%`), in-band `0/9 → 3/9`**, `check_puzzle.py` **PASS × 3** |
| **TSK-017** | P5 | FR-015, NFR-004, NFR-009 | Complete `submission/` bundle (`final-1..3.json`, `improvement_log.*`, 1-page `technical_report.pdf`, `validation_report.md`, `submission_checklist.md`, `draft_email.txt`), secret scan | Mem/Docs + Reviewer | TSK-016 | `submission/*`, `README.md` | M | `DONE` | `PDF_PAGES: 1`, `SECRET_HITS: []`, all 3 JSONs `PASS`; **awaiting user manual Git push + email send** |
| **TSK-018** | P5 | FR-016 | *(Optional P2)* Static HTML playable crossword viewer for `final-1..3.json` | Frontend | TSK-016 | `viewer/` (optional) | S | `BACKLOG` | Deferred (KISS scope) |
