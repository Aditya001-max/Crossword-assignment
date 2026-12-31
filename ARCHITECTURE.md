# ARCHITECTURE.md — System Architecture & Technical Design

> Project: **dubdub Self-Improving News Crossword Engine** (`Aditya Raj Kaushik`)
> Status: **PHASE 2 ARCHITECTURE COMPLETE — Awaiting User Approval before Phase 3 Implementation**
> Supporting Research: [RESEARCH.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/RESEARCH.md), [TECHNOLOGY_COMPARISON.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/TECHNOLOGY_COMPARISON.md), [FEASIBILITY_REPORT.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/FEASIBILITY_REPORT.md), [DECISIONS.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/DECISIONS.md)

---

## 1. Runtime Architecture Principle: Exactly Two Autonomous Agents

- **Runtime Agent 1 — Creator Agent (`src/agents/creator.py`):** Produces daily 9×9 / 8-word crosswords using `CreatorState` and autonomously updates its persistent strategy after each training round using **only** observed gameplay traces.
- **Runtime Agent 2 — Fixed Player Agent (`src/agents/player.py`):** One fixed agent running under 3 immutable `PersonaConfiguration` profiles (`sports_fan`, `entertainment_fan`, `current_affairs_fan`). Zero memory across puzzles, zero answer access, immutable across all experiments.
- **Deterministic Tools / Internal Modules** (NOT extra runtime agents): news ingestion & caching, candidate filtering, CSP/backtracking grid solver, validator, scorer, learning state validator/persister, evaluation runner, CLI.

---

## 2. Technology Stack Summary

| Layer | Selection | Version / Status | Justification |
| --- | --- | --- | --- |
| Language | Python 3.11 | `3.11.5` (verified) | Matches `check_puzzle.py`, strong LLM/data tooling |
| Data Contracts | Pydantic v2 | `2.9.2` (verified) | Strict schema separation (`PrivatePuzzle` vs `PublicPuzzle`) |
| Config / Secrets | `pydantic-settings` + `python-dotenv` | `2.5.2` / `1.0.1` (verified) | `.env` management, zero hardcoded secrets |
| News Collector | **The Guardian Open Platform API** (primary) + local JSON cache | Free dev key (500/day, 1 rps) | Archive back to 1999, exact `webPublicationDate`, `bodyText`, section tags |
| HTTP / Parsing | `httpx` + `beautifulsoup4` | `0.27.2` / `4.14.3` (verified) | Timeouts, retries, HTML sanitization |
| LLM Adapter | Thin `LLMClient` protocol supporting Anthropic Claude (`anthropic==0.115.0`) or Gemini Flash + offline `MockLLMClient` | User selects in `OQ-001` | Structured JSON outputs, cost tracking, offline deterministic tests |
| Grid Engine | Pure Python **Multi-Restart Joint Selection + Placement DFS** (free/edge-biased anchors) | Stdlib only | Empirically validated (`FEASIBILITY_REPORT.md`) — outperforms fixed-8 subset & center-row anchors dramatically |
| Learning Engine | Hybrid: online bounded numeric difficulty parameters + capped structured LLM reflection rules | Stdlib + Pydantic | Sample-efficient for `n = 5` rounds; auditable, executable, reversible |
| Persistence | Flat JSON / JSONL artifacts + SHA-256 hashes | Stdlib | Human-readable, git-diffable, directly matches submission deliverables |
| QA / Lint | `pytest` (`9.1.1`) + `ruff` (`0.16.5`) + unmodified `check_puzzle.py` | Verified installed | Fast offline testing & official conformance |

---

## 3. Architecture Diagrams (All 8 Required Views)

### 3.1 High-Level System Architecture
```mermaid
flowchart LR
    Guardian["Guardian Open Platform API\n(or Backup News Adapter)"] --> NewsMod["src/news/\nFetch, Sanitize, Date-Verify,\nDeduplicate, Categorize"]
    NewsMod --> Corpus["data/news/YYYY-MM-DD.json\n(Immutable Cached NewsCorpus)"]

    subgraph Runtime["Runtime Application (2 Agents Only)"]
        Creator["Agent 1: Creator Agent\n(src/agents/creator.py)"]
        Player["Agent 2: Fixed Player Agent\n(src/agents/player.py)"]
    end

    Corpus --> Creator
    State["state/creator_state_vN.json"] --> Creator
    Creator --> Solver["src/crossword/\nJoint CSP/DFS Builder\n+ Validator"]
    Solver --> Priv["PrivatePuzzle\n(answers + evidence)"]
    Priv --> PubFilter["DTO Firewall\n(strip answers/private fields)"]
    Corpus --> NewsFilter["PersonaNewsView Filter\n(full body for own topic,\nheadlines only for others)"]
    PubFilter --> Player
    NewsFilter --> Player
    Player --> Scorer["src/evaluation/scorer.py\n(trusted exact-match checker\n+ miss-streak enforcement)"]
    Priv --> Scorer
    Scorer --> Trace["GameplayResult (3 personas)"]
    Trace --> Learn["src/learning/\nAnalyzer + Bounded Updater\n(no player internals!)"]
    Priv --> Learn
    Learn --> NextState["state/creator_state_vN+1.json\n+ improvement_log.json/.md"]
```

### 3.2 Creator Workflow
```mermaid
flowchart TD
    Start["Load NewsCorpus (news_date) + CreatorState (vN)"] --> Extract["LLM Candidate Extraction\n(28-40 candidates w/ verbatim evidence)"]
    Extract --> Filter["Deterministic Filter\n(A-Z len 3-9, unique, exact date,\nURL http*, evidence in article)"]
    Filter --> Score["Score Candidates Using CreatorState\n(topic quota, familiarity, length,\nheadline visibility, crossing potential)"]
    Score --> Grid["Multi-Restart Joint Selection + Placement DFS\n(9x9, 8 words, connected, zero stray runs)"]
    Grid --> CheckGrid{"Valid 8-word Grid?"}
    CheckGrid -- No --> Expand["Expand/Revise Pool\n(bounded retry <= 3)"] --> Filter
    CheckGrid -- Yes --> Clue["Clue Generation / Refinement\n(guided by CreatorState clue_rules & difficulty)"]
    Clue --> LeakCheck{"Exact Substring Leak\nCheck Passed?"}
    LeakCheck -- No --> ReClue["Regenerate Leaking Clue\n(bounded retry <= 3)"] --> LeakCheck
    LeakCheck -- Yes --> Emit["Emit PrivatePuzzle + PublicPuzzle"]
```

### 3.3 Player Workflow (Per Persona, Fixed Policy)
```mermaid
flowchart TD
    Init["Reset Memory & Streak=0\nLoad Immutable PersonaConfiguration"] --> View["Receive PublicPuzzle + PersonaNewsView\n(NO answers, NO other persona history)"]
    View --> Order["Deterministic Next-Clue Selector\n(own-topic clues first, then most revealed\ncrossings, then shortest length, then ID)"]
    Order --> Done{"All 8 attempted OR\nstreak >= miss_limit?"}
    Done -- Yes --> Finalize["Compute gave_up = (streak >= miss_limit)\nwords_solved = len(solved)"]
    Done -- No --> Prompt["Build Fixed LLM Prompt\n(clue, len, crossing mask, permitted news,\nown solved words)"]
    Prompt --> Guess["Normalize Guess\n(A-Z uppercase or empty string '')"]
    Guess --> Check["Trusted Deterministic Scorer\n(exact match? Yes/No only)"]
    Check -- Exact Match --> Hit["solved.add(word); streak=0;\nreveal word letters at crossings"] --> Order
    Check -- Miss / Empty --> Miss["streak += 1;\n(NO answer revealed!)"] --> Order
```

### 3.4 Autonomous Learning Loop (5 Official Training Rounds)
```mermaid
sequenceDiagram
    participant CLI as main.py train --rounds 5
    participant News as NewsCorpus (T1..T5)
    participant C as Creator Agent (vN)
    participant P as Fixed Player (3 personas)
    participant S as Trusted Scorer
    participant L as Learning Module
    participant Log as improvement_log.json/.md

    CLI->>C: Load CreatorState v0 (baseline saved)
    loop Round r = 1..5 (zero human edits!)
        CLI->>News: Load verified day T_r
        C->>C: Build valid PrivatePuzzle + PublicPuzzle
        loop For each persona (isolated fresh context)
            P->>S: Submit guesses using PublicPuzzle + PersonaNewsView
            S-->>P: Correct/Incorrect only + crossings on solve
        end
        S->>L: GameplayResult + puzzle features (NO player internals)
        L->>L: Analyze failures (unattempted != hard) & compute persona_loss
        L->>L: Propose & validate bounded StrategyUpdate
        L->>C: Persist CreatorState v{r} (atomic)
        L->>Log: Append RoundResult + state diff + token/cost metrics
    end
    CLI->>C: Freeze CreatorState v5 (read-only)
```

### 3.5 Information Isolation Boundaries (Security Firewall)
```mermaid
flowchart TB
    subgraph PrivateZone["Trusted / Private Zone"]
        PP["PrivatePuzzle\n(answers, grid letters, evidence)"]
        CS["CreatorState\n(strategy, weights, learned rules)"]
        AC["Full NewsCorpus\n(all topics, full bodyText)"]
        SC["Deterministic Scorer\n(compares guess == answer)"]
    end

    subgraph PublicZone["Unprivileged Player Zone (Per Persona Instance)"]
        PUB["PublicPuzzle\n(grid mask '#'/'_'/'known', IDs, clues, lengths)"]
        NV["PersonaNewsView\n(bodyText ONLY if topic in persona.full_topics;\ntitle ONLY for everything else)"]
        PH["Own Attempt History\n(current puzzle only; cleared before next)"]
    end

    PP -->|"Strip answers/evidence"| PUB
    AC -->|"Topic-gated slice"| NV
    PUB --> PL["Fixed Player Agent\n(NO filesystem/tools, immutable prompt)"]
    NV --> PL
    PH --> PL
    PL -->|"guess"| SC
    PP -->|"answer key"| SC
    SC -->|"bool is_correct ONLY"| PL
```

### 3.6 Training vs. Final Held-Out Evaluation
```mermaid
flowchart LR
    Dev["Dev / Fixture Split\n(mock tests + 1-day smoke test)"] -. "Debug only" .-> FreezeCode["Freeze Code, Prompts,\nPlayer Config, Model Settings"]
    TrainDates["Training Dates T1..T5\n(5 distinct days)"] --> Loop["main.py train --rounds 5\nCreator v0 -> v1 -> v2 -> v3 -> v4 -> v5"]
    FreezeCode --> Loop
    Loop --> V5["Frozen CreatorState V5"]
    V0["Saved Baseline CreatorState V0"] --> Eval["Paired Held-Out Evaluation\n(NO learning updates allowed!)"]
    V5 --> Eval
    FinalDates["Unseen Final Dates F1..F3\n(incl. submission_date - 1 day)"] --> Eval
    Eval --> OutFinal["submission/final-1..3.json\n(from V5 ONLY; checked by check_puzzle.py)"]
    Eval --> OutReport["experiments/ablation_v0_vs_v5.json/.md"]
```

### 3.7 Error Handling and Recovery
```mermaid
flowchart TD
    Op["Step Execution\n(API / Parse / Grid / Update)"] --> Try{"Success?"}
    Try -- Yes --> Ok["Validate Schema & Proceed"]
    Try -- No --> Type{"Error Class"}
    Type -- "HTTP 429 / Timeout / 5xx" --> RetryNet["Exponential Backoff Retry\n(max 3 attempts)"] --> Try
    Type -- "Invalid JSON / Schema" --> RetryLLM["Schema Repair Prompt\n(max 2 attempts)"] --> Try
    Type -- "Grid Unsatisfiable" --> ExpandPool["Expand/Re-sample Candidate Pool\n(max 3 attempts)"] --> Try
    Type -- "Invalid StrategyUpdate" --> Reject["Reject Patch; Keep CreatorState vN;\nLog Rejection Reason"]
    Type -- "Unverified News / Budget Exceeded" --> Halt["Controlled Fail-Fast;\nSave Partial Manifest; Exit Non-Zero"]
    RetryNet -- "Exhausted" --> Halt
    RetryLLM -- "Exhausted" --> Halt
    ExpandPool -- "Exhausted" --> Halt
```

### 3.8 Data Flow and Persistence
```mermaid
flowchart LR
    D["data/news/YYYY-MM-DD.json"] --> W["src/workflows/"]
    C["config/personas.json + settings"] --> W
    S0["state/creator_state_v0.json"] --> W
    W --> SN["state/runs/<run_id>/creator_state_v1..v5.json"]
    W --> L1["logs/<run_id>/events.jsonl + run_manifest.json"]
    W --> E1["experiments/<run_id>/round_1..5_private.json\n+ improvement_log.json/.md"]
    W --> E2["experiments/ablation_v0_vs_v5.json/.md"]
    W --> SUB["submission/\nfinal-1..3.json, improvement_log.json/.md,\ntechnical_report.pdf, validation_report.md,\nsubmission_checklist.md"]
```

---

## 4. Component Responsibilities & Typed Data Contracts

All schemas live in `src/schemas/` using **Pydantic v2 (`extra="forbid"` on submission & public DTOs)**:

| Schema Name | Key Fields | Boundary Role |
| --- | --- | --- |
| `NewsArticle` | `article_id`, `topic`, `title`, `url`, `published_date`, `section`, `body_text`, `source_provider` | Raw normalized verified article |
| `NewsCorpus` | `news_date`, `fetched_at`, `timezone_convention`, `source_provider`, `sha256`, `articles[]` | One day's reproducible cached news |
| `NewsEvidence` | `article_id`, `title`, `url`, `published_date`, `evidence_quote`, `headline_contains_answer` | Grounding link from word to article |
| `WordCandidate` | `answer` (`^[A-Z]{3,9}$`), `topic`, `evidence`, `clue_draft`, `headline_visible`, `familiarity_est`, `difficulty_est`, `intersection_score`, `composite_score` | Ranked pool entry before placement |
| `CrosswordWord` | `id`, `direction`, `row` (1–9), `col` (1–9), `answer`, `clue`, `topic`, `source` | Private placed entry |
| `CrosswordGrid` | `rows: list[str]` (9×9 `[A-Z#]`), `crossings_count`, `connected: bool` | Structural grid representation |
| `PrivatePuzzle` | `puzzle_id`, `news_date`, `grid`, `words[]`, `evidences[]`, `creator_version`, `craft_metrics` | **Trusted zone only** (never passed to Player!) |
| `PublicClue` | `id`, `direction`, `row`, `col`, `length`, `clue`, `topic`, `pattern_mask` (`"__A__"`), `revealed_crossings` | Player-safe clue view (NO `answer`!) |
| `PublicPuzzle` | `puzzle_id`, `news_date`, `empty_grid_mask`, `clues[]` | Player-safe board (structurally cannot hold answers) |
| `PersonaConfiguration` | `persona_id`, `full_article_topics[]`, `miss_limit` (`3`/`4`/`6`), `description` | Frozen immutable persona spec |
| `PersonaNewsItem` | `article_id`, `topic`, `title`, `body_text: str \| None` (`None` when headline-only!) | Topic-gated news item |
| `PersonaNewsView` | `persona_id`, `news_date`, `items[]` | Authorized reading pack for one persona |
| `GuessAttempt` | `word`, `guess` (uppercase `A-Z` or `""`), `is_correct` (internal log only — omitted from submission JSON!) | Single attempt |
| `GameplayResult` | `persona`, `attempts[]`, `gave_up`, `words_solved`, `streak_at_end`, `persona_loss` | Per-persona outcome |
| `CreatorState` | `version`, `parent_version`, `topic_quotas` (sum=8), `clue_difficulty_target`, `headline_solvable_ratio`, `familiarity_bias`, `preferred_len_range`, `min_crossings`, `clue_style_rules[]` (max 6), `avoid_patterns[]` (max 6), `persona_difficulty_bias`, `learning_history_summary[]` | Executable versioned creator policy |
| `StrategyUpdate` | `evidence_summary`, `failure_patterns[]`, `proposed_changes[]`, `expected_effect`, `uncertainty_note`, `accepted`, `rejection_reason` | Validated patch produced by Reflector |
| `RoundResult` | `round_num`, `news_date`, `puzzle_id`, `creator_version_before/after`, `scores`, `total_loss`, `craft_metrics`, `strategy_update`, `llm_usage`, `duration_s`, `player_prompt_sha256` | One entry of `improvement_log.json` |
| `EvaluationResult` | `run_id`, `baseline_version`, `learned_version`, `dates[]`, `paired_scores`, `mean_loss_v0`, `mean_loss_v5`, `in_band_v0`, `in_band_v5`, `delta` | Output of `main.py evaluate` |
| `SubmissionPuzzle` | Exact `sample_puzzle.json` shape (`puzzle_id`, `news_date`, `grid`, `words[]`, `plays[]`, `extra="forbid"`) | Checked directly by `check_puzzle.py` |

---

## 5. Learning Architecture (`src/learning/`)

A **Hybrid Online Calibration + Bounded Reflection** policy (see `docs/DECISIONS.md` ADR-006):
1. **Deterministic Analyzer (`analyzer.py`):**
   - Computes `persona_loss`, `total_loss`, `premature_give_up`, **separates attempted misses from unattempted words** (never treats unattempted words as "hard"!).
   - Aggregates per-topic solve rate, headline-only vs full-article solve rate, solve rate by crossing count at attempt time, solve rate by word length.
2. **Bounded Parameter Update + LLM Reflection (`updater.py`):**
   - Calls LLM with `CreatorState vN` + `PrivatePuzzle` features + `GameplayResult` + `analyzer` summary (NO player prompt/internals).
   - Returns structured `StrategyUpdate` proposing bounded deltas (e.g., `|Δclue_difficulty_target| ≤ 0.12`, `|Δheadline_solvable_ratio| ≤ 0.15`, `|Δtopic_quota| ≤ 1` keeping `sum == 8`, add/replace/remove at most 2 concise `clue_style_rules`, capped at 6 total).
   - **Deterministic Damping & Validation:** Programmatically clamps every parameter, verifies `sum(topic_quotas.values()) == 8`, rejects any rule mentioning player internals or target gaming (e.g., "make impossible clues"), and falls back cleanly to keeping `CreatorState vN` if invalid.
3. **Executable Coupling (Proof of Learning):**
   - `topic_quotas`, `headline_solvable_ratio`, `familiarity_bias`, `preferred_len_range`, and `clue_difficulty_target` **directly control** candidate scoring & grid-selection weighting in `src/agents/creator.py`.
   - `clue_style_rules` and `avoid_patterns` **directly populate** the Creator's clue-writing prompt.
   - `tests/test_learning_causality.py` verifies changing `CreatorState` demonstrably alters candidate rankings and generated prompts.

---

## 6. Repository Structure

```text
crossword-assignment-20261231T064648Z-1-001/
├── AGENTS.md                        # Engineering harness (mandatory)
├── PRD.md                           # Requirements & acceptance criteria (mandatory)
├── ARCHITECTURE.md                  # This file (mandatory)
├── TASKS.md                         # Task tracker & lifecycle (mandatory)
├── MEMORY.md                        # Persistent project memory (mandatory)
├── MISTAKES.md                      # Mistakes & pitfall watchlist (mandatory)
├── README.md                        # Reproducible setup & CLI guide (Phase 5)
├── pyproject.toml                   # Project metadata, ruff & pytest config (Phase 3)
├── requirements.txt                 # Pinned dependencies (Phase 3)
├── .env.example                     # Safe env variable placeholders (Phase 3)
├── .gitignore                       # Ignores .env, caches, venv, raw secrets (Phase 3)
├── main.py                          # Clean CLI entry point (Phase 3)
├── crossword-assignment/            # READ-ONLY original assignment files
│   ├── check_puzzle.py
│   ├── dubdub AI intern assignment - crossword engine.pdf
│   └── sample_puzzle.json
├── docs/                            # Phase 1-2 research, design & phase reports
│   ├── RESEARCH.md
│   ├── REQUIREMENTS_TRACEABILITY.md
│   ├── TECHNOLOGY_COMPARISON.md
│   ├── FEASIBILITY_REPORT.md
│   ├── EXPERIMENT_DESIGN.md
│   ├── DECISIONS.md
│   └── phase_reports/
│       └── PHASE_1_2_REPORT.md
├── config/                          # Immutable personas.json & default creator_state_v0.json
├── prompts/                         # Versioned prompt templates (player prompt SHA-256 locked!)
├── src/
│   ├── schemas/                     # Pydantic contracts (news, puzzle, player, learning, log)
│   ├── news/                        # Guardian API client, sanitizer, date filter, cache
│   ├── crossword/                   # Joint DFS grid builder, numbering, validator, craft audit
│   ├── agents/                      # creator.py & player.py (EXACTLY 2 runtime agents)
│   ├── learning/                    # analyzer.py, updater.py, state_store.py
│   ├── evaluation/                  # scorer.py, metrics.py, ablation.py
│   ├── workflows/                   # train_loop.py, final_eval.py, submission_builder.py
│   ├── llm.py                       # Thin LLMClient protocol + provider adapters + MockLLMClient
│   └── config.py                    # Settings & spend cap loader
├── tests/                           # Offline unit, integration, leakage, regression tests
├── data/news/                       # Cached YYYY-MM-DD.json corpora (dev, T1..T5, F1..F3)
├── state/                           # creator_state_v0.json + per-run snapshots v1..v5
├── logs/                            # Structured events.jsonl & run_manifest.json
├── experiments/                     # Per-round private artifacts & V0 vs V5 ablation reports
└── submission/                      # final-1..3.json, improvement_log, technical_report.pdf, etc.
```

---

## 7. Security, Privacy, Observability & Rollback Summary
- **Isolation:** Structural DTO separation (`PrivatePuzzle` vs `PublicPuzzle`, `PersonaNewsView`) + payload inspection tests.
- **Prompt Injection:** News text stripped of HTML/control chars, length-capped, wrapped in `<untrusted_news_data>` tags.
- **Secrets:** `.env` only, never logged/committed; regex check prior to submission.
- **Observability:** `events.jsonl`, `run_manifest.json` (hashes, seeds, model IDs, token counts, estimated USD, latency, retry counts).
- **Rollback:** Atomic state writes per round (`state_v{r}.json`), immutable run IDs, rejected invalid updates keep `state_v{r-1}` unchanged.
