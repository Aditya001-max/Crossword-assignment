# Autonomous Self-Improving News Crossword Engine

> **Author:** Aditya Raj Kaushik
> **Assignment:** AI Engineer (Intern - Content Engine) — **dubdub** (*"Build a crossword engine that learns"*)
> **Repository:** https://github.com/Aditya001-max/Crossword-assignment

Two runtime autonomous agents built in plain modular Python + Pydantic v2:
1. **Creator Agent** (`src/agents/creator.py`) — builds valid **9×9, 8-word, orthogonally connected** daily news crosswords from real Guardian articles and **autonomously updates its executable `CreatorState`** across 5 daily rounds using *only* gameplay traces.
2. **Fixed Player Agent** (`src/agents/player.py`) — single immutable agent parameterized by 3 frozen personas (`sports_fan` limit `3`, `entertainment_fan` limit `4`, `current_affairs_fan` limit `6`), with strict DTO answer isolation, topic-gated news access, zero cross-puzzle memory, and a SHA-256 prompt/config fingerprint locked across every run.

All other components (news ingestion, letter-indexed joint DFS grid solver, validator, scorer, bounded learning updater, evaluation runner, 1-page PDF generator, CLI) are deterministic internal modules.

---

## Architecture

```mermaid
flowchart LR
    Guardian["Guardian Open Platform API\n(UTC use-date=published, header auth)"] --> News["src/news/\nSanitize, Date-Verify,\nDedup, Cache"]
    News --> Corpus["data/news/YYYY-MM-DD.json\n(gitignored local cache)"]

    subgraph Runtime["Exactly 2 Runtime Autonomous Agents"]
        Creator["Creator Agent\n(src/agents/creator.py)"]
        Player["Fixed Player Agent\n(src/agents/player.py)"]
    end

    State["CreatorState vN\n(bounded executable policy)"] --> Creator
    Corpus --> Creator
    Creator --> Grid["src/crossword/\nLetter-Indexed Joint DFS\n(9x9, 8 words, 0 stray runs)"]
    Grid --> Priv["PrivatePuzzle\n(trusted zone)"]
    Priv --> Firewall["DTO Firewall\n(PublicPuzzle + PersonaNewsView;\nbody_text=None off-topic)"]
    Corpus --> Firewall
    Firewall --> Player
    Player --> Scorer["TrustedScorer\n(boolean exact-match only;\nstops at 3 / 4 / 6 misses)"]
    Priv --> Scorer
    Scorer --> Learn["src/learning/\nAnalyzer + Damped Updater\n(no player internals!)"]
    Priv --> Learn
    Learn --> NextState["CreatorState vN+1\n+ improvement_log.json/.md"]
```

```mermaid
flowchart LR
    T["5 Training Days\n2026-12-17..21"] --> Loop["main.py train --rounds 5\nv0 -> v1 -> v2 -> v3 -> v4 -> v5"]
    Loop --> V5["Frozen CreatorState V5"]
    V0["Baseline V0"] --> Eval["main.py evaluate --repeats 2\n(NO learning updates!)"]
    V5 --> Eval
    F["3 Fresh Unseen Days\n2026-12-14..16"] --> Eval
    Eval --> Sub["submission/final-1..3.json\n+ ablation_v0_vs_v5.md\n+ 1-page technical_report.pdf"]
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for all 8 Mermaid diagrams and 19 typed Pydantic contracts, and [docs/FEASIBILITY_REPORT.md](docs/FEASIBILITY_REPORT.md) for empirical grid-construction benchmarks (`0%` fixed-8 subset vs. `10%` center-row DFS vs. `96.7%` free/edge-biased multi-restart joint DFS).

---

## Quick Start & Reproducible Setup

```bash
# 1. Clone and install (Python 3.11+)
git clone https://github.com/Aditya001-max/Crossword-assignment.git
cd Crossword-assignment
pip install -r requirements.txt

# 2. Configure API credentials (never commit .env!)
cp .env.example .env
# Fill in:
#   GUARDIAN_API_KEY   (free dev key: https://open-platform.theguardian.com/access/)
#   LLM_PROVIDER       (gemini | anthropic | openai)
#   LLM_MODEL          (e.g. gemini-3.5-flash)
#   GEMINI_API_KEY     (or matching provider key)
```

*(Note: Copyrighted Guardian full-article caches under `data/news/` are intentionally excluded from Git and `.gitignore`d. Regenerate them locally using `fetch-news` below. Offline tests require zero API keys.)*

---

## Reproducible Commands

```bash
# Run offline test suite & linter (0 API spend!)
python -m pytest -v
python -m ruff check src tests main.py dashboard/server.py

# Launch the interactive local dashboard (zero extra dependencies, auto-opens browser!)
python dashboard/server.py

# Validate the included submission puzzles with unmodified official checker
python crossword-assignment/check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json submission/supplementary_day_before_2026-12-30.json

# Fetch & verify real Guardian UTC corpora (official-v2 dates)
python main.py fetch-news --dates 2026-12-14 2026-12-15 2026-12-16 2026-12-17 2026-12-18 2026-12-19 2026-12-20 2026-12-21 2026-12-30

# One-command autonomous 5-round training loop (zero manual edits!)
python main.py train --rounds 5 --run-id official-v2 --dates 2026-12-17 2026-12-18 2026-12-19 2026-12-20 2026-12-21

# Frozen V5 vs V0 repeated-pass evaluation on 3 unseen dates + auto PDF report
python main.py evaluate --run-id official-v2 --train-dates 2026-12-17 2026-12-18 2026-12-19 2026-12-20 2026-12-21 --final-dates 2026-12-14 2026-12-15 2026-12-16 --repeats 2

# Regenerate 1-page PDF from existing JSON outputs (0 API spend)
python main.py report --run-id official-v2
```

---

## Crossword AI Studio (Interactive Local Dashboard)

Run `python dashboard/server.py` (single command, zero extra dependencies, auto-opens `http://127.0.0.1:8765`) to launch **Crossword AI Studio** — designed for low-text, visual interactivity powered 100% by real saved experiments and live backend events (`experiments/dashboard_runs/` only — never modifies `submission/`). Includes animated blinking **Creator & Player** mascots, scrubbing **Agent Arena** replay, clickable **Creator Workshop**, target-band **Learning Lab** (`R1–R5` + Round 4 reversal + collapsible rules), **Evidence** (`Verify All 4 Puzzles`), playable newspaper **Crossword**, **Live Studio**, light/dark modes, and a mobile bottom tab bar.

| Discover — Light Mode & Animated Robots | Discover — Dark Mode |
| :---: | :---: |
| ![Discover Light Mode](docs/screenshots/01_overview.png) | ![Discover Dark Mode](docs/screenshots/01b_overview_dark.png) |

| Agent Arena (Scrubber, Mascots & `GAVE UP`) | Creator Workshop (Clickable Grid & 8 Entries) |
| :---: | :---: |
| ![Agent Arena](docs/screenshots/02_agent_playground.png) | ![Creator Workshop](docs/screenshots/08_creator_workshop.png) |

| Learning Lab (`R1–R5`, Round 4 Reversal, `[5–6]` Band) | Evidence (`V0` vs `V5` & Official Validator) |
| :---: | :---: |
| ![Learning Lab](docs/screenshots/03_learning_lab.png) | ![Evidence](docs/screenshots/05_analytics.png) |

| Play Crossword (Live Comparison vs AI Personas) | Live Studio & Responsive Mobile (`390×844`) |
| :---: | :---: |
| ![Play Crossword](docs/screenshots/04_play_crossword.png) | ![Live Studio](docs/screenshots/06_live_studio.png) ![Mobile View](docs/screenshots/07_mobile.png) |

| Interactive Month Calendar (Future Dates Disabled) |
| :---: |
| ![Interactive Calendar](docs/screenshots/09_calendar.png) |

---

## Actual Live Experimental Results

**Environment:** `gemini-3.5-flash` (header auth, `thinkingBudget: 0`, `httpx.TransportError` retry) | Guardian Open Platform API (UTC `use-date=published`, header auth) | Constant Player Prompt SHA-256: `661c4e0ebbf54fb9...`.

### Primary Unbiased Experiment (`official-v2`)
- **Training (`2026-12-17..21`, 6m33s, 0 manual edits):** Damped bidirectional calibration moved `clue_difficulty_target`: `0.500 → 0.534 → 0.587 → 0.648 → 0.608` *(reversed downward after R4 `6/8, 4/8, 4/8`!)* `→ 0.655` — **no saturation wall!** See [submission/improvement_log.md](submission/improvement_log.md).
- **Held-Out Evaluation on 3 Fresh Unseen Dates (`2026-12-14..16`, `2×` repeated player passes = 18 persona-slots/creator):**

| Unseen Date | Puzzle | `V0` Pass-1 (S/E/CA) | `V0` Loss (μ±σ) | `V0` Gen | `V5` Pass-1 (S/E/CA) | `V5` Loss (μ±σ) | `V5` Gen |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-12-14` | `final-1.json` | `5/5/7` | `1.00±0.00` | `0` | **`6/7/6`** | **`1.00±0.00`** | `0` |
| `2026-12-15` | `final-2.json` | `7/7/7` | `3.00±0.00` | `0` | **`4*/4/6`** | **`2.00±0.00`** | `0` |
| `2026-12-16` | `final-3.json` | `8/8/8` | `6.00±0.00` | `0` | **`6/5/7`** | **`2.50±1.50`** | `0` |

*\* denotes persona reached consecutive-miss limit (`gave_up=true`). `final-1..3.json` always record deterministic Pass #1 (zero cherry-picking).*

- **Mean total loss (`persona_loss = max(0, 5 - solved, solved - 6)`):** `V0 = 3.33 ± 2.05` → **`V5 = 1.83 ± 1.07`** (**`−1.50`, `+45.0%` reduction!**)
- **Day-level record (`V5` vs `V0`):** **`2W-1T-0L`** (`0` regressions)
- **Persona-puzzle slots in target band `[5, 6]`:** `V0 = 4/18 (22.2%)` → **`V5 = 9/18 (50.0%)`**
- **News specificity avg:** `0.852 → 0.889` | **Generic filler warnings:** **`0 / 48`** words

### Supplementary Checks (Clearly Distinguished from Primary Unbiased Ablation)
1. **Day-before-submission check (`2026-12-30`):** [submission/supplementary_day_before_2026-12-30.json](submission/supplementary_day_before_2026-12-30.json) — frozen `official-v2` `V5` run on `2026-12-30` (zero learning updates). Result: **`sports_fan=7/8`, `entertainment_fan=6/8`, `current_affairs_fan=6/8`** (`total_loss=1`, **`2/3` in band**, `0` generic filler warnings, `specificity=0.863`, official `check_puzzle.py`: **`PASS`**). Kept separate because `2026-12-30` had been viewed in the earlier `official-v1` run.
2. **Archived earlier run (`official-v1`, `2026-12-22..30`):** Preserved unmodified under `experiments/official-v1/` (`mean_loss V0=4.33 → V5=3.67`, `in_band 0/9 → 3/9`). Auditing `official-v1`'s `final-2` generic-noun drift and `0.90` saturation directly motivated `official-v2`'s specificity scoring and damped bidirectional calibration.

---

## Submission Deliverables (`submission/`)
- `final-1.json`, `final-2.json`, `final-3.json` — primary unbiased `official-v2` puzzles (`check_puzzle.py` **PASS × 3**)
- `supplementary_day_before_2026-12-30.json` — frozen `V5` puzzle for `2026-12-30` (`check_puzzle.py` **PASS**)
- `improvement_log.json` / `improvement_log.md` — code-generated 5-round autonomous training log
- `technical_report.pdf` — 1-page summary report (auto-generated via `reportlab`)
- `validation_report.md` — verbatim official `check_puzzle.py` output
- `submission_checklist.md` & `draft_email.txt` (email **not** sent automatically)

---

## Known Limitations & Honest Caveats
- **Small sample size:** `n=3` unseen evaluation days (`18` repeated persona-slots/creator) quantify solver variance per puzzle, but cannot establish formal statistical significance.
- **Simulated player ≠ real reader:** LLM pretraining encodes world facts beyond headline-only text, has weaker intuition for cryptic wordplay/pattern spotting, uses fixed single-pass clue ordering (cannot skip and revisit with crossings), and retains minor nondeterminism even at `temperature=0`.
- **Single news publisher:** Guardian Open Platform skews slightly UK/international, though strong on cricket, football, films, music, politics, business, and technology.
- **Security:** All API keys load via `.env` (gitignored), transmit via HTTP headers (never query strings), and are redacted from HTTP error strings (`src/config.py:redact_secret`).

---

## Real Daily Website Mode & Deployment

`Crossword AI Studio` runs three **strictly separated modes**:
1. **Daily mode (`data/daily/YYYY-MM-DD.json`):** Uses the **frozen trained `V5` creator** (`state/runs/official-v2/creator_state_v5.json`) with **single-flight per-date locking** (one cached puzzle per UTC date, preventing duplicate API spend under concurrent visitors). Stores genuine timestamped execution events (news count, candidate extraction & exact drop reasons, grid crossings, clues, 3-persona guesses, `check_puzzle.py` output). Human gameplay scores live separately in `data/daily_human_stats.json` and **never** affect AI training.
2. **Training mode (`experiments/dashboard_runs/`):** Autonomous 5-round training (`Load 5-round training` preset in Live Studio or `python main.py train --rounds 5`).
3. **Frozen Evaluation mode (`official-v2`):** Read-only `V0` vs `V5` unseen-date archive + live unmodified `check_puzzle.py` verification.

### Key HTTP Endpoints
| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Readiness probe (`utc_date`, key presence booleans, `trained_v5_available`, cache count) |
| `GET /api/daily/today` | Current UTC date cache status (zero API spend) |
| `GET /api/daily/archive` | Lists all cached daily puzzles + human aggregate stats |
| `GET /api/daily/<YYYY-MM-DD>` | Returns cached daily puzzle with real execution events |
| `POST /api/daily/generate` | Single-flight live generation via Guardian + Gemini (`{ "date": "YYYY-MM-DD" }`) |
| `GET /api/daily/generation-status/<date>` | Real-time generation event stream while building |
| `POST /api/daily/<date>/human-score` | Anonymous aggregate visitor score (isolated from AI training) |
| `POST /api/live/start` / `pause` / `resume` / `stop` | Isolated Live Studio training run controls |
| `POST /api/validate` | Runs unmodified `crossword-assignment/check_puzzle.py` |

### Deploy Directly on Vercel (Configured & Ready)
This repo includes `vercel.json` (Fluid Compute, `maxDuration: 300s`), `api/index.py` (wrapping `DashboardHandler`), and `.vercelignore`:
1. On **vercel.com** → **Add New Project** → import `Aditya001-max/Crossword-assignment` (`main` branch).
2. Add **Environment Variables** (`Settings → Environment Variables`):
   - `GUARDIAN_API_KEY`
   - `LLM_PROVIDER` = `gemini`
   - `LLM_MODEL` = `gemini-3.5-flash`
   - `GEMINI_API_KEY`
   - `REQUEST_TIMEOUT_S` = `90`
3. Click **Deploy** → verify `https://<your-project>.vercel.app/api/health`.
- **Notes on Vercel Serverless:** Runtime caches (`data/daily/`, `data/news/`, `daily_human_stats.json`) automatically write to `/tmp/crossword_studio/` (ephemeral across cold starts), while committed `official-v2` replays, `submission/final-1..3.json`, `check_puzzle.py`, Play Crossword, and Calendar all run natively. Multi-round background training in Live Studio requires a persistent process (`python dashboard/server.py` locally or Render/Railway).

### Single-Command Launch & Persistent-Disk Hosting
```bash
# Local (default 127.0.0.1:8765)
python dashboard/server.py

# Production / Container host binding
HOST=0.0.0.0 PORT=8080 python dashboard/server.py --no-open
```
Set `GUARDIAN_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`, and `GEMINI_API_KEY` as environment variables on your host (Render, Railway, Fly.io, or Cloud Run) and mount a persistent volume at `/app/data` and `/app/state`. Never commit `.env` or runtime caches (`data/news/`, `data/daily/`, `data/daily_human_stats.json` are gitignored).
