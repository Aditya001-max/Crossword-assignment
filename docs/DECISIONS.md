# Architecture Decision Records (ADRs)

---

### ADR-001: Keep `crossword-assignment/` Read-Only
- **Status:** Accepted
- **Decision:** Never edit `check_puzzle.py`, `sample_puzzle.json`, or the assignment PDF.
- **Rationale:** Guarantees official conformance checks cannot be weakened or accidentally altered.
- **Rejected:** Copying & tweaking checker rules to relax constraints.

### ADR-002: Plain Modular Python + Pydantic v2 (No LangGraph / CrewAI)
- **Status:** Proposed (Phase 2 gate)
- **Alternatives Considered:** LangGraph, CrewAI, AutoGen.
- **Decision:** Plain Python modules (`src/`) with Pydantic v2 contracts and exactly two runtime agents (`creator.py`, `player.py`).
- **Pros:** Zero bloat, strict DTO isolation (`PrivatePuzzle` vs `PublicPuzzle`), trivial offline mocking, easy reviewer comprehension.
- **Cons:** Manual wiring of retry/logging loops (small: <100 lines total).
- **Reason for Rejection:** Heavy multi-agent frameworks add implicit message passing that weakens strict answer-leakage guarantees and adds unnecessary dependencies.

### ADR-003: Multi-Restart Joint Selection + Placement DFS (Pure Python)
- **Status:** Proposed (empirically backed)
- **Alternatives Considered:** LLM grid drawing, fixed-8-subset-then-place backtracking, center-row anchor backtracking, beam search (`w=12`), OR-Tools CP-SAT.
- **Evidence:** `bench_grid.py` & `bench_grid_v2.py` (`FEASIBILITY_REPORT.md`): Fixed-8 subset = **0/30 (0%)**, Center-row DFS = **3/30 (10%)**, Center-row Beam = **4/30 (13.3%)**, **Free/edge-biased multi-restart joint DFS = 29/30 (96.7%)** at `158ms` median (`100%` passing official `check_puzzle.py`).
- **Next Refinement:** Add occupied-cell letter indexing in `src/crossword/grid_builder.py` for ~10× speedup on larger candidate pools (32–40 words).
- **Reason for Rejection:** LLM grids fail structural rules frequently; fixed-8 and center-row fail packing feasibility; `ortools` is not installed and unnecessary for 9×9 / 8 words.

### ADR-004: Primary News Source — The Guardian Open Platform API (+ Pluggable Adapter + Local Cache)
- **Status:** Proposed (pending `GUARDIAN_API_KEY` confirmation in `OQ-002`)
- **Alternatives Considered:** NewsAPI free, GDELT DOC 2.0, NewsData.io free, World News API free, RSS feeds.
- **Pros:** Free developer key (500 calls/day, 1 rps), archive back to 1999, exact UTC `webPublicationDate` (`use-date=published`), clean `bodyText`, editorial section filtering (`sport`, `film`, `music`, `culture`, `politics`, `business`, `technology`), legal non-commercial research use.
- **Cons:** Single publisher editorial skew (UK-centric Guardian coverage, though strong on international news, cricket, football, films, music, tech, business); requires free key registration.
- **Timezone Convention:** `news_date` defined as **UTC calendar date** (`webPublicationDate[:10]`), explicitly documented.
- **Backup:** Abstract `NewsProvider` interface so `World News API` (30-day archive) or another verified adapter can plug in cleanly if needed.

### ADR-005: Sequential Single-Pass Player Protocol with Deterministic Topic-First Ordering
- **Status:** Proposed
- **Alternatives Considered:** Single-call batch solving, random ordering, multi-pass retrying missed clues.
- **Decision:** Fixed single-pass sequential loop: persona tries own-topic clues first, then highest revealed crossing count, then shortest length, then clue ID; exact match resets streak and reveals crossings; empty or wrong guess increments streak; immediate stop when `streak >= LIMIT[persona]`.
- **Pros:** Mirrors `sample_puzzle.json` ordering (`sports_fan` starts with `2D`, `5D` sports!), respects real crossing-letter progression, enforces exact `check_puzzle.py` termination, guarantees determinism & zero stalling.
- **Cons:** Real humans can skip a tough clue and revisit later with crossings (explicitly noted as a player limitation in `technical_report.pdf`).

### ADR-006: Hybrid Online Calibration + Bounded Structured LLM Reflection
- **Status:** Proposed
- **Alternatives Considered:** Unbounded prompt rewrite, RL (PPO/GRPO), LoRA fine-tuning, reflection-text-only log.
- **Decision:** `CreatorState` holds bounded interpretable knobs (`topic_quotas` summing to 8, `clue_difficulty_target`, `headline_solvable_ratio`, `familiarity_bias`, `preferred_len_range`, `min_crossings`, `persona_difficulty_bias`, max 6 concise `clue_style_rules`, max 6 `avoid_patterns`). Updated autonomously via deterministic gameplay analyzer + structured LLM `StrategyUpdate` + programmatic clamping & rollback.
- **Pros:** High sample efficiency (`n=5` rounds), transparent diffs, guaranteed causal link to creator ranking & clue prompts, low overfitting risk.
- **Cons:** Cannot discover radically novel strategies outside the state schema — acceptable trade-off for 5 rounds!

### ADR-007: Paired Baseline (`V0`) vs. Final (`V5`) Ablation on Identical Held-Out Corpora
- **Status:** Proposed
- **Decision:** Save `creator_state_v0.json` before training, run `main.py train --rounds 5` on `T1..T5`, freeze `V5`, then evaluate both `V0` and `V5` on identical frozen `F1..F3` news snapshots using the identical fixed player prompt hash. Submission `final-1..3.json` **always** come from `V5` (never cherry-picked).

### ADR-008: Strict Provider-Agnostic `LLMClient` Adapter (Single Model Across Controlled Experiment)
- **Status:** Proposed (pending `OQ-001` selection)
- **Decision:** Wrap API calls behind a tiny `LLMClient` interface supporting `MockLLMClient` (offline tests), **Anthropic Claude** (`anthropic==0.115.0` installed), or **Google Gemini Flash** (free tier option via AI Studio / `langchain-google-genai==2.1.9` installed). Keep the **same** model & temperature settings fixed throughout `V0`, training `T1..T5`, and final `F1..F3` for clean attribution.

### ADR-009: Keep Official Submission JSON Strictly Schema-Pure
- **Status:** Proposed
- **Decision:** `submission/final-1..3.json` contain **only** the exact keys defined in `sample_puzzle.json` (`extra="forbid"`). Store internal evidence quotes, `is_correct` flags, `persona_loss`, creator versions, and diagnostics in separate `experiments/` and `improvement_log.json` files.
