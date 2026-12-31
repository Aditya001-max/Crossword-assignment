# Technology Comparison & Selection

> All external API limits and pricing below were checked via web search on `2026-12-31`. Where free tiers or API terms vary, actual runtime behavior must be re-verified during the live smoke test (`TSK-012`).

---

## 1. News Sources & Historical Date-Specific Collection

Requirements: **8 distinct verified calendar days** (5 training + 3 unseen final incl. day before submission), exact `published_date == news_date`, `http*` URLs, **full article body** for persona-authorized topics (`sports`, `entertainment`, `current_affairs`), headline-only masking for other topics, reproducible caching, zero paywall bypassing.

| Option | Historical Date Depth (Free) | Full Article Body? | Topic / Section Filtering | Cost / Rate Limits | Verdict & Rationale |
| --- | --- | --- | --- | --- | --- |
| **The Guardian Open Platform API** | **Archive back to 1999** (`from-date`, `to-date`, `use-date=published`) | **Yes** (`show-fields=bodyText,headline,standfirst`) | **Yes** (`section=sport`, `film\|music\|culture`, `politics\|business\|technology`) | Free developer key (non-commercial): **500 calls/day**, **1 req/sec** | **RECOMMENDED (Primary)** — Only free, official, legal API returning clean plain-text `bodyText`, exact `webPublicationDate`, credible journalism, section tags, and full historical archive for all 8 dates. |
| **NewsAPI (`newsapi.org`)** | Free tier restricted to **last 24 hours** only | **No** (snippets only on *all* plans) | Yes (`category`) | Free dev key (no history) | **REJECTED** — Cannot fetch 8 distinct past days or full article bodies without scraping third-party sites. |
| **GDELT DOC 2.0 API** | Broad history (article lists best inside ~3 months; raw files to 2017) | **No** (URLs/titles/metadata only) | Noisy keyword filtering | Free, keyless, **1 req / 5 sec** (strict HTTP 429) | **REJECTED as primary** (optional fallback URL discovery only) — No full text; requires scraping heterogeneous sites with paywalls/anti-bot gates. |
| **NewsData.io (Free)** | **No historical archive** (~last 48h–6d rolling window) | Partial | Yes | 200 credits/day free | **REJECTED** — `from_date`/`to_date` archive queries locked behind paid plans. |
| **World News API (Free)** | Last **30 days** (`earliest-publish-date` / `latest-publish-date`) | **Yes** | Yes | 50 points/day free + attribution backlink required | **BACKUP OPTION** — Viable secondary adapter if Guardian key is unavailable and all 8 dates fall within the past 30 days. |
| **RSS Feeds (BBC / Reuters / ESPN / etc.)** | Usually latest **20–50 items only** (no historical query) | Usually title + short summary only | Per-feed | Free, keyless | **REJECTED for 8-day backfill** — Cannot reliably populate 8 distinct exact past calendar days with full bodies. |

**Important Risk / Caveat:** Current Guardian developer key terms restrict free keys to non-commercial/student/research use (fits this internship assignment!). Note that `webPublicationDate` is UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`); we should define `news_date` as the UTC publication date (`use-date=published`, matching `webPublicationDate[:10]`) and state this convention explicitly in `README.md` and `technical_report.pdf`.

---

## 2. LLM Providers & Model Selection

Requirements: Strong native JSON Schema / structured outputs, reliable instruction-following, low cost across ~50–120 calls (dev smoke + 5 training rounds + 3 unseen final + 3 baseline ablation), low latency, transparent pricing.

| Provider / Model | Pricing (per 1M tokens, verified via search) | Structured Outputs (JSON Schema) | Local SDK Status | Pros / Cons | Verdict |
| --- | --- | --- | --- | --- | --- |
| **Anthropic Claude** (`Haiku` / `Sonnet` tiers) | Search reported e.g. Haiku `$0.10` in / `$0.50` out (≤100K); Sonnet `$2.00` in / `$10.00` out *(exact model IDs & live tier prices to confirm on account before running!)* | **Yes** (native JSON Schema / strict tool use) | **`anthropic==0.115.0` installed** | Excellent instruction following & clue craft; paid API key required (`ANTHROPIC_API_KEY` not currently set) | **RECOMMENDED Option A** (Sonnet for Creator/Reflector craft, Haiku for cheaper high-volume extraction if desired — or single model for clean controlled experiment!) |
| **Google Gemini Flash** (e.g., Gemini 2.5 Flash / current Flash) | **Free tier** available via Google AI Studio (strict RPM caps; data may be used to improve Google products on free tier); low-cost paid tier | **Yes** (native JSON Schema / Pydantic) | **`langchain-google-genai==2.1.9` installed** (`google-genai` not installed) | **$0 option** for student assignment via AI Studio free tier; fast; note RPM rate limits & privacy trade-off on free tier | **RECOMMENDED Option B** (best zero-cost option; note we'd prefer tiny REST/installed SDK wrapper without pulling heavy deps) |
| **OpenAI** (`GPT-4o-mini` / `GPT-4.1-mini`) | `GPT-4o-mini`: `$0.15` in / `$0.60` out; `GPT-4.1-mini`: `$0.40` in / `$1.60` out | **Yes** (native `response_format: json_schema`) | `openai` SDK **not installed** | Very cheap & reliable JSON schemas; requires installing SDK + key | Viable alternative if user prefers OpenAI |
| **Local open-weight (Ollama)** | `$0` API cost | Variable reliability | Not verified installed | Zero cost, full offline privacy, but slower on CPU and weaker crossword clue/reasoning calibration | **REJECTED** unless user lacks all cloud API keys |

**Estimated End-to-End Token & Cost Budget (Order-of-Magnitude):**
- Per puzzle round (1 day):
  - Candidate extraction (1–2 calls, ~6K–10K input, ~2K output)
  - Optional clue refinement (1 call, ~2K input, ~0.8K output)
  - Player × 3 personas (sequential 8 clues max per persona, **avg ~6–7 calls × 3 ≈ 18–21 small calls**, OR batched-per-step; ~1.5K input, ~0.15K output each → ~30K input, ~3K output total)
  - Creator reflection (1 call, ~4K input, ~1K output)
  - **Round total ≈ 40K–45K input tokens + ~7K output tokens.**
- Full experiment (1 smoke + 5 training + 3 final + 3 baseline ablation = **12 puzzle runs**):
  - **Total ≈ ~500K–550K input tokens + ~85K–100K output tokens** (add ~30–50% headroom for retries/reruns → **~0.8M in / ~0.15M out**).
  - At **Gemini Flash Free Tier:** **$0.00** (subject to RPM pacing).
  - At **Claude Haiku-class rates** (`$0.10`/`$0.50` per MTok): **~$0.15–$0.25** total.
  - At **GPT-4o-mini rates** (`$0.15`/`$0.60` per MTok): **~$0.20–$0.30** total.
  - At **Claude Sonnet-class rates** (`$2.00`/`$10.00` per MTok): **~$3.00–$4.00** total.
  *(Note: exact final model IDs & live account pricing must be verified during `TSK-012` live smoke test!)*

---

## 3. Orchestration Framework

| Option | Complexity | Auditability / Isolation | Overhead | Verdict |
| --- | --- | --- | --- | --- |
| **Plain modular Python + Pydantic v2** | Low (~10 small modules) | **Highest** — explicit typed DTOs (`PrivatePuzzle` vs `PublicPuzzle`), zero hidden global state | Zero extra deps | **RECOMMENDED** — Two runtime agents in a deterministic loop gain nothing from graph orchestration boilerplate. |
| LangGraph | Medium | Good, but adds graph/state-reducer ceremony | Adds heavy dep tree | **REJECTED** — Overengineering for linear 2-agent pipeline. |
| CrewAI / AutoGen | High | **Worse** — implicit agent-to-agent chatter risks leaking answers or private state! | Very heavy | **REJECTED** — Harder to guarantee strict player/creator isolation and reproducibility. |

---

## 4. Candidate Extraction & Clue Generation

| Approach | Grounding / Accuracy | Crossword Suitability | Verdict |
| --- | --- | --- | --- |
| Pure NER / TF-IDF keywords | High recall, poor clue quality, poor answerability judgment | Weak | **REJECTED alone** |
| **Hybrid: LLM structured extraction + deterministic Python validation/scoring** | High (requires verbatim `evidence` quote checked against source text!) | **High** — extracts clean `A-Z` length 3–9 single-word answers with topic, visibility, familiarity, and news-grounded clue | **RECOMMENDED** |
| Unverified LLM free-text | Hallucination & clue-leak risk | Poor | **REJECTED** |

---

## 5. Self-Improvement Mechanism (5 Training Rounds!)

With **only 5 rounds × 3 personas = 15 noisy integer observations**, sample efficiency and interpretability dominate:

| Method | Sample Efficiency (n=5 rounds) | Explainability | Overfitting Risk | Executable Policy Update? | Verdict |
| --- | --- | --- | --- | --- | --- |
| **Hybrid: Online Difficulty Calibration + Bounded `CreatorState` Policy + Structured LLM Reflection** | **High** (updates interpretable priors: topic weights, clue-specificity target, headline-solvable ratio, length/crossing prefs, max 6 concise clue rules) | **Highest** — exact numeric + rule diffs logged per round | **Low** (clamped step sizes + momentum/damping + validation) | **Yes** — directly drives candidate scoring, grid objective, and clue prompt! | **RECOMMENDED** |
| Unbounded LLM prompt rewriting | Low–Medium (drifts wildly, bloats prompt) | Medium | High | Yes, but unstable | **REJECTED** |
| Full RL (PPO/GRPO) / LoRA fine-tuning | **Very Poor** (needs hundreds–thousands of episodes) | Low | Extreme | Yes, but infeasible in 5 rounds | **REJECTED** |
| Pure heuristic bandits without LLM clue rules | Medium (tunes numeric knobs, misses *why* clues failed semantically) | High | Low | Yes (numeric only) | **Subsumed** inside our Hybrid approach! |
| Pure reflection text dump (not injected back) | Zero | Low | N/A | **No** (fails assignment requirement!) | **REJECTED** |

---

## 6. Crossword Construction Algorithms
See empirical benchmark results in [FEASIBILITY_REPORT.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/FEASIBILITY_REPORT.md) and summary in [RESEARCH.md](file:///c:/Users/aarrk/Downloads/crossword-assignment-20261231T064648Z-1-001/docs/RESEARCH.md).
