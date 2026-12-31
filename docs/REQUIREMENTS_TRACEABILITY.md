# Requirements Traceability Matrix

> Source of Truth: `dubdub AI intern assignment - crossword engine.pdf`, `check_puzzle.py`, `sample_puzzle.json`, Master Instructions (`Aditya Raj Kaushik`).
> Updated: **`2026-12-31`** (after live **`official-v1`** end-to-end execution — **all mandatory `FR-001`–`FR-015` and `NFR-001`–`NFR-009` COMPLETE & VERIFIED**; `pytest`: `27 passed`, `ruff`: `All checks passed!`, unmodified `check_puzzle.py`: `PASS` × 3 on `final-1..3.json`, `PDF_PAGES: 1`, `SECRET_HITS: []`. Only manual Git push & email send remain with user approval.)

---

## 1. Functional Requirements Matrix

| Req ID | Requirement | Priority | Component | Status (Code / Offline) | Status (Live) | Verification Evidence |
| --- | --- | --- | --- | :---: | :---: | --- |
| **FR-001** | Fetch daily news (`sports`, `entertainment`, `current_affairs`, `other`) | P0 | `src/news/guardian.py` | **COMPLETE** | `BLOCKED` (key) | `test_http_clients.py` (HTTP-mocked UTC filter, dedup, thin-body, 429 retry, missing-topic error) |
| **FR-002** | Local reproducible news caching | P0 | `src/news/guardian.py` | **COMPLETE** | `BLOCKED` (key) | Disk-cache hit verified in `test_guardian_fetch_filters_dates_dedups_skips_thin_and_caches` |
| **FR-003** | Evidence-grounded candidates (`A-Z`, len 3–9, unique) | P0 | `src/agents/creator.py` | **COMPLETE** | `BLOCKED` (key) | Verbatim `_evidence_in_article` check exercised in `CreatorAgent` tests |
| **FR-004** | `9×9`, `8` words, connected, standard IDs, zero stray runs | P0 | `src/crossword/` | **COMPLETE** | N/A | `30/30` seeded pools (`5/5` sampled + `8/8` E2E via official `check_puzzle.py`); `min_crossings` wired |
| **FR-005** | No answer substring leak in clues | P0 | `validator.py`, `creator.py` | **COMPLETE** | `BLOCKED` (key) | `test_substring_clue_leak_detection_pit002` + `test_creator_refine_clues_accepts_good_and_blocks_leak` |
| **FR-006** | Official JSON schema (`extra="forbid"`) | P0 | `src/schemas/` | **COMPLETE** | `BLOCKED` (key) | `test_submission_file_no_extra_fields` + official `check_puzzle.py` on `8/8` E2E puzzles |
| **FR-007** | Fixed 3-persona player, answer & body firewall | P0 | `src/agents/player.py` | **COMPLETE** | `BLOCKED` (key) | Payload inspection + `body_text=None` + `test_player_zero_memory_across_two_sequential_puzzles` |
| **FR-008** | Miss limits (`3`/`4`/`6`), `gave_up`, `words_solved` | P0 | `player.py`, `scorer.py` | **COMPLETE** | `BLOCKED` (key) | `test_validator_catches_streak_and_gave_up_bugs_pit003` + `test_player_streak_resets_after_n_minus_1_misses` |
| **FR-009** | 1-command 5-round autonomous learning loop | P0 | `src/workflows/train_loop.py` | **COMPLETE** | `BLOCKED` (key) | `test_full_5_round_loop_and_frozen_3_day_eval_e2e` (5/5 PASS, constant `player_prompt_sha256`) |
| **FR-010** | Auto-generated improvement log (JSON + MD) | P0 | `src/workflows/train_loop.py` | **COMPLETE** | `BLOCKED` (key) | Verified generated in E2E mock run |
| **FR-011** | Frozen final run (`final-1..3.json`, incl. `submit - 1`) | P0 | `src/workflows/final_eval.py` | **COMPLETE** | `BLOCKED` (key) | Verified 3/3 official PASS + date-overlap leakage guard in E2E test |
| **FR-012** | Paired `V0` vs `V5` baseline ablation | P1 | `final_eval.py`, `metrics.py` | **COMPLETE** | `BLOCKED` (key) | `ablation_v0_vs_v5.json/.md` verified in E2E test |
| **FR-013** | Clue craft / enjoyability audit | P1 | `src/crossword/validator.py` | **COMPLETE** | `BLOCKED` (key) | `compute_craft_metrics` produces clue length/crossing/topic/generic-warning stats |
| **FR-014** | Versioned atomic state persistence & rollback | P1 | `src/learning/` | **COMPLETE** | `BLOCKED` (key) | `MST-003` fixed + `test_learner_rollback_on_malformed_reflection` + `test_learning_causality_changes_candidate_ranking` |
| **FR-015** | 1-page `technical_report.pdf` & `submission/` kit | P0 | `report_pdf.py`, `submission_builder.py` | **COMPLETE** | `BLOCKED` (key) | Automated `reportlab` PDF verified **`len(reader.pages) == 1`** via `pypdf` + `validation_report.md` PASS |

## 2. Non-Functional Requirements Matrix

| Req ID | Requirement | Status (Code / Offline) | Status (Live) | Verification Evidence |
| --- | --- | :---: | :---: | --- |
| **NFR-001** | Zero answer leakage & player immutability | **COMPLETE** | `BLOCKED` (key) | DTO firewall + payload inspection + SHA-256 hash |
| **NFR-002** | 100% official `check_puzzle.py` pass | **COMPLETE** | `BLOCKED` (key) | Subprocess `check_puzzle.py` PASS on sample + `5/5` grid + `8/8` E2E |
| **NFR-003** | Prompt-injection defense | **COMPLETE** | `BLOCKED` (key) | `test_news_sanitizer_strips_html_and_neutralizes_injection_tags` |
| **NFR-004** | Secrets hygiene | **COMPLETE** | **COMPLETE** | `SECRET_HITS: []`; `.gitignore` excludes `.env` |
| **NFR-005** | Reproducibility | **COMPLETE** | `BLOCKED` (key) | Seeded determinism test + manifest schema + corpus SHA-256 |
| **NFR-006** | Cost/token/latency observability & spend cap | **COMPLETE** | `BLOCKED` (key) | `BudgetExceededError` + retry/repair tested on `GeminiRest`/`OpenAIRest`/`Anthropic` mocks |
| **NFR-007** | Modularity, typing, `ruff`, offline `pytest` | **COMPLETE** | **COMPLETE** | `ruff check src tests main.py` → `All checks passed!`; `pytest` → **`27 passed in 21.95s`** |
| **NFR-008** | Cross-platform CLI | **COMPLETE** (Win verified) | N/A | `test_cli_guards_and_validate` + `main.py validate` PASS |
| **NFR-009** | Honest reporting | **COMPLETE** | **COMPLETE** | Zero fabricated live data, honest self-audit & `BLOCKED` flags |
