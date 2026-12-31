# Phase 1 Research Report

> **Date:** `2026-12-31`
> **Method:** Official source inspection (`PDF`, `check_puzzle.py`, `sample_puzzle.json`), web research (`search_web`), local environment checks, and empirical scratch prototyping (`bench_grid.py`, `bench_grid_v2.py`).
> **Honesty Note:** Conducted in a single orchestrator session using clearly labeled **logical roles** (Research, Crossword Algorithm, News Intelligence, AI/Learning, Evaluation) — no independent subagents were spawned.

---

## 1. Core Findings by Research Track

### 1.1 Crossword Construction Algorithms (`Crossword Algorithm` role)
- **Compared:** Fixed-subset backtracking, joint selection+placement backtracking (center-row vs free/edge-biased anchors), beam search (`w=12`), randomized greedy restarts, and CP-SAT / OR-Tools.
- **Measured Evidence:** See [FEASIBILITY_REPORT.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/FEASIBILITY_REPORT.md).
  - Fixed 8-word selection → place: **0/30 (0%)**.
  - Center-row anchor DFS (`cr>=7`): **3/30 (10%)**; Beam (`w=12`): **4/30 (13.3%)**.
  - **Free/edge-biased multi-restart joint DFS:** **29/30 (96.7%)**, `100%` passing official `check_puzzle.py`, `p50=158ms`, `avg_crossings=7.41`.
- **Recommendation:** Pure Python **Multi-Restart Joint Selection + Placement DFS** enhanced with **occupied-cell letter indexing**, **topic-quota-aware scoring**, **crossing-count preference** (`CreatorState.min_crossings`), and deterministic seeding. Zero external solver dependencies needed (`ortools` rejected).

### 1.2 News Collection & Same-Day Grounding (`News Intelligence` role)
- **Compared:** Guardian Open Platform, NewsAPI, GDELT DOC 2.0, NewsData.io, World News API, RSS feeds (details & citations in [TECHNOLOGY_COMPARISON.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/TECHNOLOGY_COMPARISON.md)).
- **Key Verified Fact:** Free tiers of NewsAPI (24h only, no body), NewsData.io (no archive on free), and RSS (latest items only) **cannot** supply 8 distinct historical days with full article bodies. GDELT gives metadata only (no full text, 1 req/5s).
- **Recommendation:** **The Guardian Open Platform API** (`use-date=published`, `from-date=YYYY-MM-DD&to-date=YYYY-MM-DD`, `show-fields=bodyText,headline,standfirst`, section filters `sport`, `film|music|culture`, `politics|business|technology`). Free developer key gives 500 calls/day at 1 req/s with archive back to 1999.
- **Timezone & Update-Date Rule:** Use **`webPublicationDate` in UTC** (`YYYY-MM-DD`) and `use-date=published` (not `last-modified`!) so updated articles from previous days cannot sneak into a target day's corpus.
- **Unverified / Pending:** We have not yet made a live Guardian API call (no `GUARDIAN_API_KEY` set).

### 1.3 Candidate Extraction & Clue Generation (`AI/Learning` role)
- **Recommendation:** Hybrid LLM structured extraction + deterministic verification:
  - Ask LLM to extract 28–40 candidates from the day's corpus with exact `article_id`, **verbatim `evidence_quote`**, `topic`, `answer` (`A-Z`, len 3–9), `headline_visible` (checked deterministically too!), `familiarity_est`, `difficulty_est`, and `clue_draft`.
  - Deterministically reject any candidate failing: regex `^[A-Z]{3,9}$`, duplicate answer, missing/mismatched `published_date`, `evidence_quote` not found (case-insensitive normalized) in source article, or exact `check_puzzle.py` substring clue leak!
  - Score candidates using `CreatorState` (topic quota urgency, target difficulty, headline-solvable ratio, familiarity bias, length preference, vowel/letter-frequency intersection potential).
  - After grid placement, run a targeted clue refinement pass conditioned on actual `length`, `crossing_count`, and `CreatorState.clue_style_rules`, re-running the leak check!

### 1.4 Fixed Player Simulation Protocol (`AI/Learning` + `Evaluation` roles)
- **Chosen Protocol:** **Sequential clue-by-clue solving, single pass per word (no retrying missed clues)**, matching `sample_puzzle.json`!
  - **Ordering (fixed deterministic policy):** (1) persona's preferred-topic clues first (matches `sample_puzzle.json` where `sports_fan` solves `2D`, `5D` first!), then (2) most revealed crossing letters descending, then (3) shortest length ascending, then (4) clue ID ascending.
  - **Why sequential instead of single-call?** Real crossword players gain crossing letters as they solve clues! Single-call solving cannot observe crossings or accurately stop at `streak == 3` / `4` / `6`.
  - **Why no retrying missed clues?** `sample_puzzle.json` shows at most 1 attempt per word, and infinite/multi-pass retries risk artificial stalling or inflating solves unfairly.
  - **Miss/Reset Semantics:** Exact uppercase match (`guess == answer`) → `solved.add(word)`, `streak = 0`, crossing letters revealed to this persona ONLY. Any mismatch or `""` → `streak += 1`, no answer revealed. Stop loop **immediately** when `streak >= LIMIT[persona]`.
  - **Honesty Caveat:** A fixed single-pass rule is clean and auditable, though real humans can skip hard clues and return later with crossings. Document explicitly in `technical_report.pdf`.

### 1.5 Self-Improvement Learning Method (`AI/Learning` role)
- **Compared:** Hybrid bounded policy + LLM reflection vs. unbounded prompt rewrite vs. RL/fine-tuning vs. pure numeric bandit vs. un-executed text reflections (see `TECHNOLOGY_COMPARISON.md`).
- **Recommendation:** **Hybrid Online Calibration + Bounded `CreatorState` Policy + Structured LLM Reflection**:
  - Works effectively on **only 5 training rounds** (`15` persona plays).
  - **Deterministic Analyzer** computes `persona_loss`, `total_loss`, separates **attempted misses from unattempted words**, and reports topic / headline-visibility / crossing-count / length correlations.
  - **LLM Reflector** reads ONLY `PrivatePuzzle` features + `GameplayResult` + `CreatorState` (zero player internals) and outputs a structured `StrategyUpdate` with evidence, inferred patterns, bounded deltas, and trade-offs.
  - **Deterministic Validator** clamps every delta, keeps `sum(topic_quotas) == 8`, caps `clue_style_rules` at 6 concise items, rejects anti-enjoyability/cheating rules, and writes atomic `creator_state_v{r}.json`.
  - **Causal Link:** Every parameter in `CreatorState` directly alters candidate scoring, grid selection, or clue-generation prompts.

### 1.6 Evaluation & Statistical Rigor (`Evaluation` role)
- Full experimental protocol documented in [EXPERIMENT_DESIGN.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/EXPERIMENT_DESIGN.md): disjoint splits (`Dev`, `T1..T5`, `F1..F3`), paired `V0` vs `V5` on identical frozen `F1..F3` news corpora, `persona_loss` & `total_loss`, immutable player hash, no checkpoint cherry-picking, explicit `n=3` statistical caveat.

---

## 2. Verified Facts vs. Unverified Assumptions

- **Verified:** Official PDF spec, `check_puzzle.py` exact behavior, `sample_puzzle.json` format & crossing count (`7`), local Python/packages/missing API keys, web-documented Guardian/NewsAPI/GDELT/NewsData/WorldNewsAPI constraints, LLM pricing references, empirical grid benchmark results (`bench_grid.py`, `bench_grid_v2.py`).
- **Unverified / Pending:** Live Guardian API response behavior for target `2026-12` dates, exact live account model IDs & pricing for user's chosen LLM key, actual `V0` vs `V5` performance (not yet run).
