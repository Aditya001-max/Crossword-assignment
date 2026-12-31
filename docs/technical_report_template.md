# Self-Improving News Crossword Engine — One-Page Technical Report

> **Author:** Aditya Raj Kaushik | **Assignment:** AI Engineer (Intern - Content Engine), dubdub
> *(Populate bracketed `[LIVE]` fields directly from `experiments/<run_id>/improvement_log.json` and `ablation_v0_vs_v5.json` after executing the live run!)*

## 1. System Architecture & Key Choices
Two runtime autonomous agents in plain modular Python + Pydantic v2: **(1) Creator Agent** (`src/agents/creator.py`) and **(2) Fixed Player Agent** (`src/agents/player.py`) parameterized by three immutable personas (`sports_fan`, `entertainment_fan`, `current_affairs_fan`). Deterministic tools handle news ingestion (**The Guardian Open Platform API**, UTC `use-date=published`, cached locally), CSP grid construction, exact validation (subprocess `check_puzzle.py`), scoring, and bounded state updates.

## 2. What We Evaluated & Rejected
- **Grid Construction:** Benchmarked 5 strategies against unmodified `check_puzzle.py` (`docs/FEASIBILITY_REPORT.md`): fixed 8-word selection → backtrack **0/30 (0%)**, center-row anchor DFS **3/30 (10%)**, beam search **4/30 (13.3%)**, random greedy restarts **26/30 (86.7%)**, **free/edge-biased multi-restart joint DFS 29/30 (96.7%, 158 ms median)** — upgraded with occupied-cell letter indexing (`30/30` in pytest). Rejected LLM grid drawing and OR-Tools.
- **Orchestration & Learning:** Rejected LangGraph/CrewAI (implicit chatter weakens isolation), RL/fine-tuning (`n=5` too small), and unbounded prompt rewrites (drift/bloat). Selected **hybrid online calibration + bounded `CreatorState` + structured LLM reflection** (zero-sum `topic_quotas`, clamped deltas, raw-invariant checks, max 6 concise clue rules).
- **News Sources:** Rejected NewsAPI/NewsData.io free tiers (no historical archive), GDELT primary (no full text), and RSS (latest items only).

## 3. Information Isolation & Anti-Cheating
- Structural DTO firewall (`PublicPuzzle` omits answers/unrevealed letters; `PersonaNewsView` sets `body_text=None` for non-preferred topics).
- Trusted scorer returns boolean correctness only. Player stops immediately at streak `3 / 4 / 6` (single-pass deterministic ordering: own topic first → most crossings → shortest → ID).
- Player prompt + persona config SHA-256 hash `[LIVE: player_prompt_sha256]` verified constant across all runs; zero cross-puzzle memory.

## 4. What the Creator Learned (5 Autonomous Rounds)
- **Round 1–5 Summary (`improvement_log.md`):** `[LIVE: per-round scores, total_loss progression, key parameter/rule deltas applied]`
- **Causal Proof:** Automated test confirms `CreatorState` updates directly shift candidate rankings and clue-generation prompts (not passive logs).

## 5. Held-Out Evaluation (`V0` Baseline vs. Frozen `V5` on 3 Unseen Days)
- **Dates (`F1..F3`, incl. `submission_date - 1`):** `[LIVE: dates]`
- **Mean Total Loss (`persona_loss = max(0, 5 - solved, solved - 6)`):** `V0 = [LIVE]` → `V5 = [LIVE]` (delta `[LIVE]`)
- **In-Band Persona Slots (`[5, 6]`):** `V0 = [LIVE]/9` → `V5 = [LIVE]/9`
- **Official `check_puzzle.py`:** `[LIVE: 3/3 PASS]` | **Total API Cost:** `[LIVE]`

## 6. Did It Genuinely Improve? & Player Limitations
- **Honest Verdict:** `[LIVE: state plainly whether V5 beat V0 on unseen dates and why; note n=3 unseen days = 9 persona slots cannot establish formal statistical significance.]`
- **Where the Simulated Player Differs from a Real Person:** (1) LLM pretraining encodes world facts beyond "headline-only" text; (2) weaker intuition for wordplay, cryptic phrasing, and partial pattern recognition; (3) single-pass fixed clue ordering cannot skip a hard clue and revisit later with crossings (amplifying `sports_fan` limit=3 cliffs); (4) minor LLM nondeterminism across runs even at `temperature=0`.
