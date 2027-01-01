# Crossword AI Studio — Self-Improving News Crossword Engine

> **Live Website:** **[https://crossword-agent.vercel.app/](https://crossword-agent.vercel.app/)**
> **Author:** Aditya Raj Kaushik
> **Assignment:** AI Engineer (Intern - Content Engine) — **dubdub** (*"Build a crossword engine that learns"*)
> **Repository:** [github.com/Aditya001-max/Crossword-assignment](https://github.com/Aditya001-max/Crossword-assignment)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-crossword--agent.vercel.app-1b4233?style=for-the-badge)](https://crossword-agent.vercel.app/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/pytest-36%2F36%20passing-225840?style=for-the-badge)](#how-to-run--test-locally)
[![Validator](https://img.shields.io/badge/check__puzzle.py-4%2F4%20PASS-659e50?style=for-the-badge)](#submission-deliverables)
[![License: MIT](https://img.shields.io/badge/License-MIT-d7eb98?style=for-the-badge&labelColor=1b4233)](LICENSE)

---

## What This Project Does (30-Second Overview)

Every day, this system reads **real, date-verified news from The Guardian** and builds a valid **9×9, 8-word connected crossword**.

It uses **exactly two autonomous runtime agents**:

1. **Creator Agent** (`src/agents/creator.py`) — extracts news-grounded entities, builds a connected 9×9 grid with zero accidental words, writes leak-free clues, and **autonomously updates its persistent strategy (`CreatorState`)** after each round using *only* gameplay feedback.
2. **Fixed Player Agent** (`src/agents/player.py`) — a **single immutable agent** running as **3 separate reader personas** with strict answer isolation and topic-gated news access:
   - **Sports fan** — full articles for cricket, football & sports; headlines only for everything else; gives up after **3** consecutive misses.
   - **Entertainment fan** — full articles for films, music & celebrities; headlines only for everything else; gives up after **4** consecutive misses.
   - **Current affairs fan** — full articles for politics, business & technology; headlines only for everything else; gives up after **6** consecutive misses.

**The Learning Goal:** Solving *all 8 words* is **not** the goal. Great crosswords feel challenging yet fair — so the Creator optimizes to keep **all three personas inside 5–6 solved words out of 8** (`persona_loss = max(0, 5 - solved, solved - 6)`). Lower loss is better (`0` = perfect).

---

## Live Website Guide (`https://crossword-agent.vercel.app/`)

No setup required — open **[crossword-agent.vercel.app](https://crossword-agent.vercel.app/)** and explore every part of the project in seconds:

| Tab | What Reviewers Can See & Do |
| --- | --- |
| **Discover** | Animated **Creator & Player** mascots, headline KPIs (`−45%` loss, `9/18` in target band, `5/5` rounds), **Today's Daily Puzzle** status, **Calendar (`📅`)** with future dates disabled, and quick jump cards. |
| **Agent Arena** | Scrub step-by-step (`0.75×–4×`) through **real recorded guesses**, **revealed crossing letters before each attempt**, miss streaks, **`GAVE UP`** triggers, and real timestamped Creator events. |
| **Creator Workshop** | Click any cell or word card to highlight its entry, clue, verbatim evidence quote, Guardian source link, **strategy & craft metrics strip**, and 6 instant structural `✓ Pass` checks. |
| **Learning Lab** *(Self-Improvement Loop)* | Click **`▶ Animate V0 → V5`** to watch the **5-node feedback loop** across **all 5 dates (`2026-12-17` to `2026-12-21`)** — real mini `9×9` round crossword, verdict badge, feedback received, exact **`Applied Strategy Changes`** diffs, **`Effect on Next Puzzle`** causal check, Round 4 **`↓ Reversal`**, clickable SVG charts, active rules, and constant Player SHA-256 lock (`661c4e0ebb…`). |
| **Tech & Algos** | **Empirical Phase 1 crossword benchmark chart** (`0%` → `10%` → `13.3%` → `86.7%` → **`96.7%`**) + 6 expandable rationale cards (*Why chosen · Alternatives rejected · Evidence*). |
| **Evidence** | Baseline `V0` vs Frozen `V5` bar charts, `[5–6]` target-band comparison, persona breakdown, repeated-run `μ±σ` table, **live `Verify All 4 Puzzles` (`check_puzzle.py`)**, honest limitations, and **Inspect / Download** buttons for every raw JSON, Markdown, and 1-page PDF report. |
| **Play** | Fully interactive `9×9` newspaper crossword (arrows, `Space` direction toggle, `Backspace`, live clock, `localStorage` persistence, `Reveal letter/word`, `Check puzzle`, and comparison vs all 3 AI personas). |
| **Live Studio** | Isolated multi-round live runner with `Load 5-round training` preset, date chips, Start/Pause/Resume/Stop, and telemetry *(multi-round background training runs locally via `python dashboard/server.py`; disabled on Vercel Serverless due to ephemeral `/tmp` storage)*. |

> **Want to verify the live generator on Vercel?** Click **`📅`** in the top bar → go to **December 2026** → select e.g. **`31`** or **`28`** to run Guardian + Gemini live and inspect real execution events. *(Early-UTC days like `2027-01-01` honestly report `insufficient_news` with exact per-topic article counts rather than fabricating news.)*

---

## System Architecture

All supporting components (news ingestion, grid solver, validator, scorer, bounded learning updater, evaluation runner, PDF generator, CLI) are **deterministic Python modules**, keeping the runtime strictly at **2 autonomous agents**.

```mermaid
flowchart LR
    Guardian["Guardian Open Platform API\n(UTC use-date=published, header auth)"] --> News["src/news/\nSanitize · Date-Verify · Dedup"]
    News --> Corpus["Verified NewsCorpus\n(YYYY-MM-DD UTC)"]

    subgraph Runtime["Exactly 2 Autonomous Runtime Agents"]
        Creator["Creator Agent\nsrc/agents/creator.py"]
        Player["Fixed Player Agent\nsrc/agents/player.py"]
    end

    State["CreatorState vN\n(bounded executable policy)"] --> Creator
    Corpus --> Creator
    Creator --> Grid["src/crossword/\nLetter-Indexed Joint DFS\n(9×9 · 8 words · 0 stray runs)"]
    Grid --> Priv["PrivatePuzzle\n(trusted zone)"]
    Priv --> Firewall["DTO Isolation Firewall\nPublicPuzzle + PersonaNewsView\n(body_text=None off-topic)"]
    Corpus --> Firewall
    Firewall --> Player
    Player --> Scorer["TrustedScorer\n(exact match only;\nstop at 3 / 4 / 6 misses)"]
    Priv --> Scorer
    Scorer --> Learn["src/learning/\nAnalyzer + Damped Updater\n(gameplay feedback only!)"]
    Priv --> Learn
    Learn --> NextState["CreatorState vN+1\n+ improvement_log.json/.md"]
```

### Three Strictly Separated Modes

```mermaid
flowchart LR
    T["1. Autonomous Training\n5 distinct days (2026-12-17..21)\nV0 → V1 → V2 → V3 → V4 → V5"] --> V5["Frozen CreatorState V5"]
    V5 --> E["2. Frozen Evaluation\n3 unseen days (2026-12-14..16)\nV0 vs V5 · 2× passes · NO learning"]
    V5 --> D["3. Daily Website Mode\nSingle-flight cache per UTC date\nHuman play isolated from AI"]
```

Deep-dive docs: [ARCHITECTURE.md](ARCHITECTURE.md) (8 Mermaid diagrams, 19 typed Pydantic schemas) · [docs/FEASIBILITY_REPORT.md](docs/FEASIBILITY_REPORT.md) · [docs/DECISIONS.md](docs/DECISIONS.md) · [docs/EXPERIMENT_DESIGN.md](docs/EXPERIMENT_DESIGN.md)

---

## Key Technology & Algorithm Choices

| Layer | Chosen | Why & Key Evidence | Rejected Alternatives |
| --- | --- | --- | --- |
| **LLM** | `gemini-3.5-flash` (REST via `httpx`, `x-goog-api-key`, `thinkingBudget: 0`) | Reliable structured JSON, low latency, free-tier friendly, `Retry-After` + empty-candidate recovery | `gemini-2.5-flash` (`404` deprecated on new keys), fine-tuning (impossible in 5 rounds) |
| **News Source** | Guardian Open Platform API (`use-date=published` UTC) | Historical UTC dates, full article bodies for persona gating, deterministic verbatim quote verification | Paywalled scraping, RSS feeds (no historical archive), unverified snippets |
| **Crossword Solver** | Letter-indexed Multi-Restart Joint Selection + Placement DFS (free/edge anchors) | Solves **29/30 (96.7%)** at **`158ms` median** with zero stray 2+ letter runs | Fixed-8 backtrack (`0/30 = 0%`), center-row DFS (`3/30 = 10%`), beam (`4/30 = 13.3%`), LLM placement (hallucinates coordinates), OR-Tools (heavy dep) |
| **Self-Improvement** | Damped bidirectional online calibration + bounded LLM reflection (`CreatorState`) | Sample-efficient for `n=5` rounds; adjusts **both up and down** (no saturation wall — Round 4 reversed `0.648 → 0.608`) | RL / policy gradient (needs hundreds of episodes), uncontrolled prompt rewriting |
| **Player Isolation** | Separate `PublicPuzzle` + `PersonaNewsView` Pydantic DTOs + SHA-256 lock | Structural prevention of answer/article leakage + verifiable immutability (`661c4e0ebbf5…`) | Prompt-only "don't peek" instructions |
| **Orchestration & Validation** | Plain Python + Pydantic v2 + unmodified `crossword-assignment/check_puzzle.py` | Minimal, testable, zero framework overhead, strict official schema validation | LangGraph / heavy agent frameworks |

---

## Actual Experimental Results (`official-v2`)

**Environment:** `gemini-3.5-flash` | Guardian Open Platform API (UTC) | Constant Player Prompt SHA-256: `661c4e0ebbf54fb9...`

### 1. Autonomous 5-Round Training (`2026-12-17` to `2026-12-21`, zero manual edits)

| Round | News Date | Version | Scores (S / E / CA) | Loss | Clue Difficulty | Duration | Player Hash |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **R1** | `2026-12-17` | `V0 → V1` | `6 / 6 / 7` | `1` | `0.500 → 0.534` | `108s` | `661c4e0ebbf5` |
| **R2** | `2026-12-18` | `V1 → V2` | `7 / 8 / 8` | `5` | `0.534 → 0.587` | `73s` | `661c4e0ebbf5` |
| **R3** | `2026-12-19` | `V2 → V3` | `7 / 7 / 8` | `4` | `0.587 → 0.648` | `65s` | `661c4e0ebbf5` |
| **R4** | `2026-12-20` | `V3 → V4` | `6 / 4 / 4` | `2` | **`0.648 → 0.608`** *(↓ reversal)* | `71s` | `661c4e0ebbf5` |
| **R5** | `2026-12-21` | `V4 → V5` | `7 / 8 / 6` | `3` | `0.608 → 0.655` | `73s` | `661c4e0ebbf5` |

Full logs: [submission/improvement_log.md](submission/improvement_log.md) · [submission/improvement_log.json](submission/improvement_log.json)

### 2. Unbiased Held-Out Evaluation (`V0` vs Frozen `V5`, 3 Fresh Unseen Dates, `2×` Repeated Passes)

| Unseen Date | Puzzle | `V0` Pass-1 (S/E/CA) | `V0` Loss (μ±σ) | `V5` Pass-1 (S/E/CA) | `V5` Loss (μ±σ) | Generic | Specificity |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-12-14` | `final-1.json` | `5/5/7` | `1.00±0.00` | **`6/7/6`** | **`1.00±0.00`** | `0 → 0` | `0.86 → 0.93` |
| `2026-12-15` | `final-2.json` | `7/7/7` | `3.00±0.00` | **`4*/4/6`** | **`2.00±0.00`** | `0 → 0` | `0.84 → 0.86` |
| `2026-12-16` | `final-3.json` | `8/8/8` | `6.00±0.00` | **`6/5/7`** | **`2.50±1.50`** | `0 → 0` | `0.85 → 0.88` |

*\* reached consecutive-miss limit (`gave_up=true`). `final-1..3.json` always store deterministic Pass #1 (zero cherry-picking).*

- **Mean total loss:** `V0 = 3.33 ± 2.05` → **`V5 = 1.83 ± 1.07`** (**`−1.50`, `−45.0%` reduction**)
- **Target-band achievement (`[5–6]`):** `V0 = 4/18 (22.2%)` → **`V5 = 9/18 (50.0%)`**
- **Day-level record (`V5` vs `V0`):** **`2W-1T-0L`** (`0` regressions)
- **Persona mean solves (`V0 → V5`):** Sports `6.67 → 5.33` · Entertainment `6.67 → 5.33` · Current affairs `7.33 → 6.33`
- **Generic filler warnings:** **`0 / 48`** | **Avg news specificity:** `0.852 → 0.889`

### 3. Supplementary Verification (Clearly Separated from Primary Ablation)
- **Day-before-submission check (`2026-12-30`):** [submission/supplementary_day_before_2026-12-30.json](submission/supplementary_day_before_2026-12-30.json) — frozen `V5`, `sports_fan=7/8`, `entertainment_fan=6/8`, `current_affairs_fan=6/8` (`loss=1`, `2/3` in band, `0` generic warnings, `check_puzzle.py`: **`PASS`**).
- **Live Daily Generation (`2026-12-28` & `2026-12-31`):** Verified live via `/api/daily/generate` with `0` retries and `check_puzzle.py`: **`PASS`** (`2026-12-28`: `6/8 · 5/8 · 8/8`, `loss=2`, `2/3` in band; `2026-12-31`: `7/8 · 7/8 · 7/8`, `loss=3`).
- **Archived earlier run (`official-v1`, `2026-12-22..30`):** Preserved unmodified under `experiments/official-v1/` (`mean_loss V0=4.33 → V5=3.67`); auditing its `0.90` difficulty saturation directly motivated `official-v2`'s damped bidirectional calibration and specificity scoring.

---

## Screenshots

| Discover — Animated Mascots & Live Stats | Discover — Dark Mode |
| :---: | :---: |
| ![Discover Light Mode](docs/screenshots/01_overview.png) | ![Discover Dark Mode](docs/screenshots/01b_overview_dark.png) |

| Agent Arena (Scrubber, Crossings & `GAVE UP`) | Creator Workshop (Clickable Grid & 8 Entries) |
| :---: | :---: |
| ![Agent Arena](docs/screenshots/02_agent_playground.png) | ![Creator Workshop](docs/screenshots/08_creator_workshop.png) |

| Self-Improvement Loop (`V0 → V5`, Round 4 Reversal) | Evidence (`V0` vs `V5` & Official Validator) |
| :---: | :---: |
| ![Self-Improvement Loop](docs/screenshots/03_learning_lab.png) | ![Evidence](docs/screenshots/05_analytics.png) |

| Play Crossword (Comparison vs AI Personas) | Interactive Month Calendar (Future Dates Disabled) |
| :---: | :---: |
| ![Play Crossword](docs/screenshots/04_play_crossword.png) | ![Interactive Calendar](docs/screenshots/09_calendar.png) |

| Live Studio (Isolated Control Center) | Mobile Layout (`390×844`) |
| :---: | :---: |
| ![Live Studio](docs/screenshots/06_live_studio.png) | ![Mobile View](docs/screenshots/07_mobile.png) |

---

## How to Run & Test Locally

### 1. Install
```bash
git clone https://github.com/Aditya001-max/Crossword-assignment.git
cd Crossword-assignment
pip install -r requirements.txt
```

### 2. Configure API Keys (never commit `.env`)
```bash
cp .env.example .env
```
Add your keys in `.env`:
```env
GUARDIAN_API_KEY=your_free_guardian_key     # https://open-platform.theguardian.com/access/
LLM_PROVIDER=gemini                          # gemini | anthropic | openai
LLM_MODEL=gemini-3.5-flash
GEMINI_API_KEY=your_gemini_key
REQUEST_TIMEOUT_S=90
```
*(Offline tests and inspecting saved experiments require **zero** API keys.)*

### 3. Single-Command Local Studio Launch
```bash
python dashboard/server.py
```
Opens **`http://127.0.0.1:8765`** automatically (includes Live Studio multi-round training and persistent local caching under `data/daily/`).

### 4. One-Command 5-Round Autonomous Training (Assignment Requirement)
```bash
# Step 1 (if dates aren't cached yet in data/news/): fetch verified UTC Guardian articles
python main.py fetch-news --dates 2026-12-27 2026-12-28 2026-12-29 2026-12-30 2026-12-31

# Step 2: run all 5 rounds autonomously in ONE command (zero manual edits between rounds!)
python main.py train --rounds 5 --run-id demo-5rounds --dates 2026-12-27 2026-12-28 2026-12-29 2026-12-30 2026-12-31

# Optional: frozen V5 vs V0 repeated evaluation on 3 unseen dates + auto 1-page PDF
python main.py evaluate --run-id official-v2 --train-dates 2026-12-17 2026-12-18 2026-12-19 2026-12-20 2026-12-21 --final-dates 2026-12-14 2026-12-15 2026-12-16 --repeats 2
```

### 5. Offline Tests, Lint & Official Validator (`$0` API Spend)
```bash
python -m pytest -v                                   # 36/36 tests passing
python -m ruff check src tests main.py dashboard/server.py api/index.py
python crossword-assignment/check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json submission/supplementary_day_before_2026-12-30.json
```

---

## HTTP API Reference

| Endpoint | Method | Purpose |
| --- | :---: | --- |
| `/api/health` | `GET` | Readiness probe (`runtime`, `storage_ephemeral`, `utc_date`, key booleans, `trained_v5_available`) |
| `/api/runs` | `GET` | Lists available experiments + cached Guardian dates |
| `/api/run/<run_id>` | `GET` | Full run payload (`improvement_log`, `ablation`, `states`, `puzzles`, headline-only `news_summaries`) |
| `/api/daily/today` | `GET` | Current UTC date cache status (zero API spend) |
| `/api/daily/archive` | `GET` | Lists all cached daily puzzles + aggregate visitor stats |
| `/api/daily/<YYYY-MM-DD>` | `GET` | Returns cached daily puzzle + real execution events |
| `/api/daily/generate` | `POST` | Single-flight live generation (`{ "date": "YYYY-MM-DD" }`; rejects future dates with `400`) |
| `/api/daily/generation-status/<date>` | `GET` | Live timestamped event stream while generating |
| `/api/daily/<date>/human-score` | `POST` | Anonymous aggregate visitor score (isolated from AI training) |
| `/api/download/<artifact>` | `GET` | Safe allowlisted download/inline preview for `submission/` & ablation files |
| `/api/validate` | `POST` | Runs unmodified `crossword-assignment/check_puzzle.py` |
| `/api/live/{start,pause,resume,stop,status}` | `POST`/`GET` | Isolated multi-round Live Studio runner (local/container mode) |

---

## Deployment

### Vercel (Live Now — Configured via `vercel.json` + `api/index.py`)
1. Import `Aditya001-max/Crossword-assignment` (`main`) at [vercel.com/new](https://vercel.com/new).
2. Add environment variables: `GUARDIAN_API_KEY`, `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash`, `GEMINI_API_KEY`, `REQUEST_TIMEOUT_S=90`.
3. Deploy — Fluid Compute (`maxDuration: 300s`) runs live daily generation and `check_puzzle.py` natively; `pyproject.toml` declares all runtime dependencies cleanly.

### Render / Railway (Persistent Disk + Multi-Round Live Studio)
```bash
# Build: pip install -r requirements.txt
# Start: python dashboard/server.py --host 0.0.0.0 --port $PORT --no-open
# Health check: /api/health
```
Mount a persistent volume at `/app/data` and `/app/state` so cached daily puzzles and live runs persist across restarts.

---

## Repository Structure

```text
├── api/index.py                 # Vercel Python Serverless entrypoint
├── dashboard/                   # Crossword AI Studio (HTML/CSS/JS + local server)
├── src/
│   ├── agents/                  # Exactly 2 runtime agents: creator.py & player.py
│   ├── crossword/               # Letter-indexed joint DFS solver & validator
│   ├── evaluation/              # TrustedScorer, DTO isolation & ablation metrics
│   ├── learning/                # Damped bidirectional updater & reflection logic
│   ├── news/                    # Guardian UTC collector & prompt-injection sanitizer
│   ├── daily.py                 # Single-flight daily puzzle cache & human stats
│   ├── llm.py                   # Provider-agnostic REST client + Retry-After
│   ├── schemas.py               # 19 typed Pydantic contracts
│   └── workflows/               # Training loop, evaluation runner & PDF generator
├── submission/                  # Official verified deliverables (untouched)
├── experiments/official-v2/     # Primary unbiased run (V0->V5 + repeated ablation)
├── state/runs/official-v2/      # Creator checkpoints v0..v5 & frozen state
├── tests/                       # 36 offline unit, isolation & API tests
├── vercel.json / .vercelignore  # Vercel Fluid Compute configuration
├── pyproject.toml               # Runtime deps, ruff & pytest config
├── main.py                      # Single-entry CLI
└── LICENSE                      # MIT License
```

---

## Submission Deliverables (`submission/`)

- `final-1.json`, `final-2.json`, `final-3.json` — primary unbiased `official-v2` unseen-date puzzles (**`check_puzzle.py`: PASS × 3**)
- `supplementary_day_before_2026-12-30.json` — frozen `V5` puzzle for `2026-12-30` (**`PASS`**)
- `improvement_log.json` & `improvement_log.md` — auto-generated 5-round autonomous training log
- `technical_report.pdf` — 1-page technical summary report
- `validation_report.md` — verbatim official validator output
- `submission_checklist.md` & `draft_email.txt` *(not sent automatically)*

---

## Security, Privacy & Known Limitations

- **Secret hygiene:** All API keys load via `.env` (gitignored), transmit strictly via HTTP headers (`api-key`, `x-goog-api-key`), and are redacted from error messages (`src/config.py:redact_secret`).
- **Untrusted news isolation:** Article text is wrapped inside explicit data delimiters and never treated as instructions.
- **No copyrighted caches in Git:** `data/news/`, `data/daily/`, and `data/daily_human_stats.json` are excluded via `.gitignore` and `.vercelignore`.
- **Honest limitations:**
  - `n=3` unseen evaluation dates (`18` repeated persona-slots/creator) show strong calibration signal, not formal statistical significance.
  - LLM players retain pretrained world knowledge beyond headline-only text, use fixed single-pass clue ordering, and exhibit minor nondeterminism even at `temperature=0`.
  - Guardian Open Platform skews slightly UK/international.
  - On Vercel Serverless, `/tmp` storage is ephemeral across cold starts and multi-round background training is intentionally disabled (available locally via `python dashboard/server.py`).

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
