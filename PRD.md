# PRD.md — Product Requirements Document

> Project: **dubdub Self-Improving News Crossword Engine**
> Source Specification: [dubdub AI intern assignment - crossword engine.pdf](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/crossword-assignment/dubdub%20AI%20intern%20assignment%20-%20crossword%20engine.pdf) (4 pages)
> Validator: [check_puzzle.py](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/crossword-assignment/check_puzzle.py)
> Example Format: [sample_puzzle.json](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/crossword-assignment/sample_puzzle.json)
> Author: **Aditya Raj Kaushik** (`Crossword Assignment - Aditya Raj Kaushik` → `supan@godubdub.com`)
> Status: **PHASE 1–2 PLANNING COMPLETE — Awaiting User Approval before Phase 3**

---

## 1. Project Overview and Problem Statement

This project fulfills the **AI Engineer (Intern - Content Engine)** assignment from **dubdub**: *"Build a crossword engine that learns."*

Daily news crosswords are hard to calibrate manually: if clues are too vague or overly specialized, casual readers give up early; if clues are too obvious, everyone breezes through without challenge. The goal is to build a two-agent system — a **Self-Improving Creator Agent** and a **Fixed Player Agent** (simulating three reader personas) — where the creator autonomously turns one day's real news into a valid 9×9, 8-word crossword and **improves itself automatically across 5 daily rounds using only how the player played**, with zero human intervention between rounds.

The final frozen creator is then evaluated on **3 unseen days of news** (including the day before submission), producing 3 validated puzzle JSON files, a code-generated improvement log, and a concise 1-page reflection.

---

## 2. Product Vision and Objectives

- **Vision:** A trustworthy, reproducible, genuinely self-improving news crossword engine whose puzzles pass strict structural validation, cite real same-day news, hit the sweet-spot difficulty band (**5–6 of 8 words solved** per persona), and feel fun and fair to human players.
- **Primary Objectives:**
  1. **OBJ-1:** Generate structurally valid, connected, 9×9, 8-word crosswords grounded strictly in real news from `news_date`.
  2. **OBJ-2:** Simulate three realistic, immutable player personas with asymmetric article access and strict consecutive-miss give-up limits.
  3. **OBJ-3:** Implement a genuine, auditable, autonomous self-improvement loop across 5 distinct days in a single command.
  4. **OBJ-4:** Demonstrate *real* improvement (measured against an un-tuned Round-0/baseline creator on held-out unseen days, not just overfitting training days).
  5. **OBJ-5:** Deliver clean, runnable code, 3 `check_puzzle.py`-passing final puzzles (`final-1`, `final-2`, `final-3`), machine-generated improvement log, and a sharp 1-page summary.

---

## 3. Target Users and Personas

### 3.1 Human Stakeholders
- **Assignment Reviewer (dubdub AI Engineering Team):** Evaluates how the creator works and improves, tool/model/algorithm choices and rationale, whether improvement is real (not rigged), and whether the puzzles are enjoyable to play.
- **Human Crossword Player (End User Proxy):** Reads daily news casually and wants clever, accurate, fair clues grounded in real current events — not trivial fill-in-the-blanks or unsolvable trivia.
- **Project Owner / Developer (User):** Runs the system reproducibly via one command, inspects logs, reviews cost/results, and submits the package to `supan@godubdub.com`.

### 3.2 Simulated Game Personas (Assignment-Mandated, Immutable)

| Persona ID | Reads Full Articles On | Everything Else | Gives Up After (Consecutive Misses) | Target Words Solved (of 8) |
| --- | --- | --- | --- | --- |
| `sports_fan` | Cricket, football, other sports | Headlines only | **3** | 5 or 6 |
| `entertainment_fan` | Films, music, celebrities | Headlines only | **4** | 5 or 6 |
| `current_affairs_fan` | Politics, business, tech | Headlines only | **6** | 5 or 6 |

---

## 4. User Journeys and Use Cases

- **UC-1 (One-Command 5-Round Self-Improvement):** Developer runs one CLI command (e.g., `python -m src.cli run-loop --dates ...`). The engine ingests 5 distinct days' news, executes Round 1 → Round 5 automatically (create puzzle → play with all 3 personas → validate → creator reflects on play logs only → creator updates its persistent strategy/prompts/parameters), writes per-round artifacts and the improvement log.
- **UC-2 (Frozen Final 3-Day Run):** Developer runs the frozen final creator state on 3 unseen news dates (including the day before submission). Produces `final-1.json`, `final-2.json`, and `final-3.json` in exact schema.
- **UC-3 (Validation Gate):** Every generated puzzle is validated by `python crossword-assignment/check_puzzle.py <file>` before being accepted or submitted.
- **UC-4 (Baseline vs. Final Comparison):** Developer runs the initial (pre-learning) creator on the same 3 unseen dates as an ablation/control to produce honest evidence of whether self-improvement generalizes.
- **UC-5 (Reviewer Inspection):** Reviewer clones repo, reads `README.md` and `ONE_PAGER.md`, verifies improvement log, inspects the 3 final JSON puzzles, and checks `check_puzzle.py` passes on all 3.

---

## 5. Functional Requirements

| ID | Priority | Category | Requirement |
| --- | --- | --- | --- |
| **FR-001** | P0 | News Ingestion | Fetch/load real news articles for a specified `YYYY-MM-DD` date across `sports` (cricket, football, other sports), `entertainment` (films, music, celebrities), `current_affairs` (politics, business, tech), and optionally `other`. Every article must retain `title`, `url` (`http*`), `published_date` (matching `news_date`), `topic`, and full text / summary body. |
| **FR-002** | P0 | News Caching | Persist each day's normalized news snapshot locally (e.g., `data/news/YYYY-MM-DD.json`) so runs are reproducible, auditable, and avoid refetching or drifting across ablations. |
| **FR-003** | P0 | Creator — Candidate Selection | Select answer words (`A-Z` uppercase only, length ≥ 3, unique, answerable from that day's news) and draft engaging, fair clues tied strictly to the source article. |
| **FR-004** | P0 | Creator — Grid Construction | Deterministically assemble a **9×9 grid** containing **exactly 8 words**, all orthogonally connected into a single component, with standard crossword numbering (`1A`, `1D`, ...), **zero stray unintended runs of length ≥ 2**, and 100% letter agreement at crossings. |
| **FR-005** | P0 | Creator — Clue Safety | Ensure no clue contains its answer (case-insensitive, non-alpha stripped: `answer.lower() in re.sub(r"[^a-z]", "", clue.lower())`). |
| **FR-006** | P0 | Schema Validation | Every puzzle JSON must match `sample_puzzle.json` and pass `python crossword-assignment/check_puzzle.py <file>` with exit code `0`. |
| **FR-007** | P0 | Player — Isolation & Immutability | Implement a single fixed Player Agent parameterized only by persona profile (`sports_fan`, `entertainment_fan`, `current_affairs_fan`). The player has **zero memory between puzzles**, **never changes** across rounds/final run, and **never receives answers** (only clues, grid shape/lengths, crossing letters from its *own* solved guesses, full article body for its preferred topic, and headlines only for other topics). |
| **FR-008** | P0 | Player — Strict Attempt Semantics | For each persona, record ordered `attempts` (`word`, `guess`). Empty string `""` counts as a miss. Maintain consecutive-miss streak (resets to `0` on exact match). **Stop immediately** once `streak == LIMIT[persona]` (3 / 4 / 6). Set `gave_up = (streak >= LIMIT[persona])` and `words_solved = len(solved)`. |
| **FR-009** | P0 | Self-Improvement Loop | Run **5 rounds** on 5 distinct dates via **one command**, with zero manual edits between rounds. After each round, the Creator receives **only its own generated puzzle + each persona's play results** (never the player's internal prompt/code/hidden state), diagnoses why personas under- or over-solved, updates its own persisted state (strategy parameters, topic/difficulty targeting, clue-crafting rules, and/or evolved prompt guidelines), and generates the next round's puzzle. |
| **FR-010** | P0 | Improvement Log | Programmatically generate an improvement log (structured JSON/JSONL + human-readable Markdown view) with one entry per round showing: round number, `news_date`, `puzzle_id`, words solved & `gave_up` per persona, diagnostic observations, exact diff/description of what the creator changed, and creator state version/hash. |
| **FR-011** | P0 | Final Frozen Run | Provide a CLI command that freezes the final creator state (no further updates) and generates 3 puzzles on 3 unseen dates (including the day before submission) with `puzzle_id` values `"final-1"`, `"final-2"`, and `"final-3"`, played by all 3 personas. |
| **FR-012** | P1 | Real-Improvement Control (Ablation) | Provide a CLI command to run the **un-improved Round-0/baseline creator** on the exact same 3 unseen final dates so improvement can be tested honestly without cherry-picking. |
| **FR-013** | P1 | Playability & Quality Audit | Compute automated craft metrics per puzzle (average clue length, crossing count/density, answer variety, topic distribution, duplicate/generic word flags, clue-news grounding check) to ensure puzzles are enjoyable, not trivially rigged to hit 5–6 solves. |
| **FR-014** | P1 | State Versioning & Rollback | Snapshot `creator_state` after every round (`state_r0.json` .. `state_r5.json`) so every evolution step is inspectable, diffable, and reversible if an update breaks generation. |
| **FR-015** | P1 | One-Page Report Data | Export summary statistics (per-round solves, distance from target band `[5, 6]`, baseline vs. final unseen performance, token/cost totals) to ground `ONE_PAGER.md`. |
| **FR-016** | P2 | Static HTML Puzzle Viewer | Optional read-only local HTML viewer rendering the 3 final puzzles as playable/inspectable crosswords alongside persona play traces (no backend required). |
| **FR-017** | P2 | Human Play Mode | Optional CLI/HTML interactive mode allowing a human reviewer to try solving a generated puzzle themselves. |

---

## 6. Non-Functional Requirements

| ID | Priority | Category | Requirement |
| --- | --- | --- | --- |
| **NFR-001** | P0 | Integrity / Anti-Cheating | No hardcoded answer leaks to the player, no tuning the player to match the target, no hand-editing creator state/prompts between rounds. |
| **NFR-002** | P0 | Validation Reliability | 100% of accepted round puzzles and final submission puzzles MUST pass `check_puzzle.py` with zero errors. Failed candidate generations retry deterministically (bounded retries) before escalating. |
| **NFR-003** | P0 | Prompt-Injection Security | Treat all scraped/fetched news headlines and article text as untrusted data; sanitize/truncate and isolate inside structured delimiters so embedded text cannot override agent instructions. |
| **NFR-004** | P0 | Secrets Hygiene | No API keys, tokens, or credentials committed to Git, written to logs, or stored in `MEMORY.md` / puzzles / improvement logs. |
| **NFR-005** | P1 | Reproducibility | Re-running with cached news snapshots + pinned dependencies produces structurally identical validation behavior; all random tie-breaks use recorded seeds; LLM temperature/model IDs are logged per run. |
| **NFR-006** | P1 | Cost & Latency Observability | Log per-round LLM call counts, prompt/completion tokens, estimated USD cost (if pricing configured), wall-clock latency, and retry counts. Support a configurable max budget/call cap. |
| **NFR-007** | P1 | Maintainability | Clean modular Python architecture (`src/`), type hints, Pydantic contracts, `ruff` clean, `pytest` suite runnable offline using deterministic mock LLM adapters. |
| **NFR-008** | P1 | Portability | Works cleanly on Windows (PowerShell, Python 3.11+) and Linux/macOS with standard pip requirements. |
| **NFR-009** | P2 | Puzzle Enjoyability | Prefer vivid, fair, informative clues (no lazy "Answer is a noun from X news" templates, no obscure acronyms/uncommon proper nouns unless heavily supported by headline/crossings). |

---

## 7. Feature Priorities & Scope

### MVP Scope (P0 — Must Ship)
- `FR-001` through `FR-011`
- `NFR-001` through `NFR-004`
- Complete submission deliverables: runnable codebase + `README.md`, 3 final JSON puzzles (`final-1.json`, `final-2.json`, `final-3.json`) passing `check_puzzle.py`, code-written improvement log, and `ONE_PAGER.md`.

### P1 — High-Value Engineering Quality (Strongly Recommended)
- `FR-012` through `FR-015` (baseline vs. final unseen ablation, automated playability audit, state snapshots/diffs, grounded report stats)
- `NFR-005` through `NFR-008` (reproducibility, observability, offline mock-LLM test suite, cross-platform CLI)

### P2 — Nice to Have (Only After MVP + P1 Verified)
- `FR-016` (static HTML crossword previewer)
- `FR-017` (interactive human play mode)

### Out-of-Scope
- Web server / hosted SaaS / user authentication / database server (overengineering for this CLI assignment).
- Fine-tuning / RLHF weight updates on LLM models (disproportionate cost & opacity; structured prompt + policy parameter self-improvement is interpretable, auditable, and works on 5 rounds).
- Mobile apps, multiplayer leaderboards, ads, or automated email sending (user sends submission email manually).
- Changing the player's persona definitions or miss limits.

---

## 8. Business and Technical Constraints

1. **Exact `check_puzzle.py` Rules (Verified from source):**
   - `SIZE = 9` (9 strings of 9 chars matching `[A-Z#]+`).
   - `WORDS = 8` (exact unique IDs and unique uppercase answers, each length ≥ 3).
   - Every maximal horizontal/vertical run of ≥ 2 non-`#` cells in the grid MUST appear in `words` with exact matching `(direction, row, col, answer)` where `row`, `col` are **1-indexed** from top-left and numbering scans row-major for cells starting an across or down word.
   - All non-`#` cells must form a **single 4-connected component**.
   - `news_date` valid ISO date (`YYYY-MM-DD`); `puzzle_id` non-empty (`final-1`, `final-2`, `final-3` for final run).
   - `topic` ∈ `{"sports", "entertainment", "current_affairs", "other"}`.
   - `answer.lower() not in re.sub(r"[^a-z]", "", clue.lower())` (substring check after stripping non-letters!).
   - `source.url` starts with `http`; `source.published_date == news_date`.
   - `plays` contains exactly one entry each for `sports_fan`, `entertainment_fan`, `current_affairs_fan`.
   - Attempt streak strictly enforced: cannot continue after hitting `LIMIT[persona]`, `gave_up == (streak >= LIMIT[persona])`, `words_solved == len(solved)`.
2. **Temporal Constraint:** Final run requires **3 unseen days of news**, including **the day before submission** (if submitting on `2026-12-31`, must include `2026-12-30`). The 5 learning rounds must use **5 different days** that do not overlap with the 3 final days (total **8 distinct news dates**!).
3. **Submission Format:** Email `supan@godubdub.com` with subject `Crossword Assignment - Your Full Name` containing: repo link + run steps, 3 puzzle JSONs, code-generated improvement log, and 1-page summary.

---

## 9. Success Metrics & Acceptance Criteria

Primary optimization loss (balancing difficulty around `[5, 6]` solved words per persona):

- `persona_loss = max(0, 5 - words_solved, words_solved - 6)`
- `total_loss = sum(persona_loss for all three personas)` (range `0..15`; `0` = all 3 personas in target band `[5, 6]`)

| Metric | Target | Measurement |
| --- | --- | --- |
| Structural validity | **100%** (8/8 loop + final puzzles) | `python crossword-assignment/check_puzzle.py <file>` exits `0` |
| News provenance & grounding | **100%** words have real `http*` URL, `published_date == news_date`, and verbatim `evidence` quote | Automated audit + spot check of URLs/titles |
| Personas in target band (final 3 unseen puzzles) | Track honestly (`x/9` in `[5, 6]`, goal ≥ 7/9) | Computed from `submission/final-1..3.json` |
| Total & mean difficulty loss (`V0` vs `V5`) | Compare honestly on identical 3 unseen dates (`mean_loss(V5) < mean_loss(V0)` if genuine improvement occurred) | Paired ablation report |
| Worst-persona loss & premature give-up rate | Diagnostic breakdown per persona | `evaluation_report.json` |
| Loop autonomy | **1 command**, **0 manual edits** between rounds | Single CLI run manifest + timestamped state snapshots |
| Player fairness / isolation | **0** answer leaks, **0** cross-puzzle memory, fixed prompt SHA-256 hash across all runs | Automated payload inspection tests + manifest hash |
| Clue craft / enjoyability | Zero duplicate/banned trivial clues; readable concise clues; real variety | Automated craft audit + human spot-check |

---

## 10. Risks and Open Questions

### Key Risks
- **RSK-001 (News Access / Date-Filtered Archive):** Free news APIs/RSS feeds often serve only the *latest* 24–72h rather than 8 distinct historical days cleanly separated by topic (`sports`, `entertainment`, `current_affairs`), or strip full article bodies behind paywalls. *Mitigation:* Design a pluggable news adapter (e.g., The Guardian Open Platform API free tier / NewsAPI / GDELT / RSS snapshots) with strict `published_date` filtering and cached local JSON snapshots.
- **RSK-002 (Statistical Noise Over 5 Rounds):** 5 rounds × 3 personas = only 15 noisy binary-ish target evaluations; an unconstrained LLM creator can easily overreact/oscillate or overfit one weird day. *Mitigation:* Use structured, bounded, interpretable policy parameters + evidence-based clue guidelines (conservative step sizes, explicit hypothesis tracking, rollback if validity/score regresses).
- **RSK-003 (Overly Easy / Gaming the Target):** A naive creator might trivially "hit 5–6" by putting 2 gibberish impossible clues alongside 6 baby clues — terrible for human enjoyment! *Mitigation:* Track clue-fairness quality guards and avoid unanswerable/obscure trick words; aim for natural, enjoyable calibration via crossing structure, clue specificity, and topic mix.
- **RSK-004 (Word-Count / Crossing Feasibility):** Strict 9×9 grid with exactly 8 words, all connected, zero stray 2-letter parallel adjacency runs. LLM-generated grids fail this constantly. *Mitigation:* **Never let the LLM draw the 9×9 grid directly.** Use a deterministic Python CSP/backtracking grid builder over a ranked candidate word pool (e.g., 20–35 news-derived words).
- **RSK-005 (LLM Player Realism Gap):** An LLM player may know famous facts from pretraining even from headlines only, or conversely miss obvious paraphrases; also attempt *order* strongly affects `gave_up` (especially `sports_fan` limit = 3!). *Mitigation:* Document honestly in `ONE_PAGER.md` where the simulated player differs from a real human, keep player ordering deterministic & realistic (preferred topic first, then highest-confidence/crossing-assisted), and never exploit player quirks unrealistically.
- **RSK-006 (Substring Clue Leak Bug):** Simple word-boundary regex misses substring matches like `"ACTOR"` inside `"FACTORY"` or `"MEDIA"` inside `"IMMEDIATE"`. *Mitigation:* Run the exact `check_puzzle.py` normalization check inside clue validation before grid assembly.

### Open Questions (Require User Input Before Implementation)
- **OQ-001 (LLM Provider & Budget):** Which LLM provider/model should we use (e.g., **Anthropic Claude** — `anthropic==0.115.0` installed; **Google Gemini** — `langchain-google-genai==2.1.9` installed; or OpenAI)? What is the maximum API budget ceiling (USD) for development + 5-round loop + 3-day final run + baseline ablation?
- **OQ-002 (News Source Choice & API Keys):** Do you have (or prefer registering a free key for) a date-filterable news source such as **The Guardian Open Platform** (gives full article text + exact dates + section filters, free dev key!), **NewsAPI**, **GNews**, or RSS feeds (free, no key, but harder to get 8 clean historical dates with full bodies)?
- **OQ-003 (Submission Date & Date Window):** Today's local date is `2026-12-31`. Is your target submission date today (making final days e.g. `2026-12-28`, `2026-12-29`, `2026-12-30` and 5 loop days `2026-12-23` through `2026-12-27`), or a different date?
- **OQ-004 (Git Repo & Author Confirmed):** Author name is confirmed as **Aditya Raj Kaushik** (`Crossword Assignment - Aditya Raj Kaushik`). Confirm whether to initialize Git at this workspace root (keeping `crossword-assignment/` untouched) or inside a clean `news-crossword-agents/` subfolder.
- **OQ-005 (Optional P2 Viewer):** Do you want only the CLI + JSON/Markdown deliverables (recommended KISS scope), or also a lightweight static HTML crossword viewer to let reviewers click through the 3 final puzzles visually?
