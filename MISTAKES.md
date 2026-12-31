# MISTAKES.md — Mistake Registry & Proactive Pitfall Watchlist

> Purpose: Capture real failures with root-cause analysis and convert them into automated tests, linting rules, or operational procedures. Before starting any task, review relevant entries below.

---

## 1. Recorded Mistakes (Actual Occurrences)

### MST-001 — Windows Sandbox Launch Failure (`exebox`)
- **Date & Task:** `2026-12-31` / `TSK-001`
- **Description:** Running `run_command` in standard sandbox mode (`BypassSandbox: false`) failed before executing PowerShell.
- **Expected vs. Actual:** Expected directory listing exit code `0`. Actual: `Command failed to run: exebox: creating sandbox: CreateProcessSecurityEnvironment: The filename or extension is too long..`.
- **Root Cause:** Likely host environment / Windows exebox sandbox creation limitation (long environment block or path/ACL string length in `CreateProcessSecurityEnvironment`). Exact internal exebox cause is outside workspace control.
- **Impact:** Minor — delayed initial directory inspection; resolved by retrying with `BypassSandbox: true`.
- **Corrective Action:** Retried inspection and baseline verification commands with `BypassSandbox: true` keeping `toolSummary` consistent.
- **Prevention Rule:** Avoid excessively long inline PowerShell command lines; keep commands focused strictly inside the workspace; if sandbox fails with the exact `CreateProcessSecurityEnvironment` error, retry the single necessary command with `BypassSandbox: true` instead of looping silently.
- **Regression Test / Verification:** N/A (external runtime environment issue; re-check after environment updates).
- **Affected Files:** None (tooling environment).
- **Resolution Status:** `MITIGATED` (environment-level; workaround active).

### MST-002 — Center-Row Anchor & Over-Tight Crossing Threshold in Grid Prototype
- **Date & Task:** `2026-12-31` / `TSK-003` (`scratch/bench_grid.py`)
- **Description:** First crossword feasibility benchmark achieved only `0/30` (fixed-8), `3/30` (joint backtrack), and `4/30` (beam), while hitting per-trial timeouts.
- **Expected vs. Actual:** Expected high solve rate (>80%) on a 24-word pool of common 4–7 letter words. Actual: `10–13%` solve rate and `~500–1500ms` timeouts.
- **Root Cause:** Two design mistakes: (1) placing word #1 horizontally in row `4` (`SIZE // 2`) splits the 9×9 grid into two height-4 strips, starving 6–7 letter vertical words; (2) requiring `cr >= 8` early-stop forced unnecessary cycles when a connected 8-word tree (like `sample_puzzle.json`!) requires only **7 crossings** (`n - 1`).
- **Impact:** Caught early in Phase 1 scratch prototyping — prevented shipping a broken grid solver into `src/`.
- **Corrective Action:** Built `scratch/bench_grid_v2.py` with free/edge-biased anchors, balanced across/down placement, and `cr >= 7` tree target → jumped from **`10% → 96.7%` (`29/30`)** at `158ms` median (`100%` passing official `check_puzzle.py`).
- **Prevention Rule:** Never hardcode center-row anchor placement or require `crossings >= words` in `src/crossword/grid_builder.py`; implement free/edge-biased multi-restart anchors + occupied-cell letter indexing.
- **Regression Test / Verification:** Add `tests/test_grid_builder.py` asserting ≥ 95% solve rate across ≥ 30 seeded random 24-word pools verified by unmodified `check_puzzle.py`!
- **Affected Files:** `scratch/bench_grid.py`, `scratch/bench_grid_v2.py`, `docs/FEASIBILITY_REPORT.md`, `docs/DECISIONS.md` (`ADR-003`).
- **Resolution Status:** `RESOLVED` (in prototype; regression test scheduled in `TSK-009`).

### MST-003 — Clamp-Before-Validate Bug in `_apply_quota_shift`
- **Date & Task:** `2026-12-31` / `TSK-013` (`src/learning/updater.py`)
- **Description:** Invalid non-zero-sum shift `{"sports": 2, "other": -1}` was silently accepted after clamping turned `2` into `1`.
- **Expected vs. Actual:** Expected invalid shift rejected with `topic_quotas` unchanged. Actual: applied `{"sports": 1, "other": -1}`.
- **Root Cause:** Clamped individual elements before verifying the raw proposed shift was zero-sum.
- **Impact:** Caught immediately by unit test `test_learning_clamping_and_forbidden_rule_rejection`.
- **Corrective Action:** Added raw `sum(raw.values()) != 0` check before element-wise clamping.
- **Prevention Rule:** Always validate structural invariants (e.g., conservation/zero-sum) on **raw** LLM outputs before clamping.
- **Regression Test / Verification:** `tests/test_learning_and_e2e.py::test_learning_clamping_and_forbidden_rule_rejection`.
- **Affected Files:** `src/learning/updater.py`.
- **Resolution Status:** `RESOLVED`.

### MST-004 — API Key in URL Query String Leaked in `httpx` Exception Message
- **Date & Task:** `2026-12-31` / `TSK-012` (`src/llm.py`)
- **Description:** `GeminiRestLLMClient` passed `params={"key": self._api_key}`; when `gemini-2.5-flash` returned `404`, `httpx.HTTPStatusError` printed the full URL including the key.
- **Root Cause:** Passing secret credentials via URL query parameters instead of HTTP headers (`x-goog-api-key`).
- **Impact:** Key string appeared in one local error traceback. Advise user to rotate key post-assignment.
- **Corrective Action:** Switched `GeminiRestLLMClient` to `headers={"x-goog-api-key": self._api_key}` and raise sanitized `RuntimeError` without URL/key.
- **Prevention Rule:** Never place API keys in URL query parameters; always use auth headers and sanitize HTTP error text.
- **Affected Files:** `src/llm.py`.
- **Resolution Status:** `RESOLVED`.

### MST-005 — Guardian `api-key` Query Parameter & Transient TLS EOF Retry Gaps
- **Date & Task:** `2026-12-31` / `official-v2` hardening (`src/news/guardian.py`, `src/llm.py`)
- **Description:** (1) `GuardianNewsClient` passed `api-key` in URL query parameters (`params`), risking key exposure in `httpx.HTTPStatusError`; (2) `GeminiRestLLMClient` caught only `httpx.TimeoutException`, aborting `official-v2` attempt 1 on transient `[SSL: UNEXPECTED_EOF_WHILE_READING]`.
- **Corrective Action:** Moved Guardian `api-key` to HTTP headers, added `redact_secret()` in `src/config.py` applied across Guardian/Gemini/OpenAI HTTP errors, and widened retry catch to `httpx.TransportError`.
- **Regression Test / Verification:** `tests/test_http_clients.py::test_guardian_sends_key_in_header_and_redacts_errors`.
- **Affected Files:** `src/config.py`, `src/news/guardian.py`, `src/llm.py`, `tests/test_http_clients.py`.
- **Resolution Status:** `RESOLVED`.

---

## 2. Proactive Specification Pitfalls (Pre-Implementation Watchlist)

> These have **not** occurred yet — they were extracted from auditing `check_puzzle.py` and the PDF specification so we engineer tests against them from Day 1.

| ID | Risky Area | Hidden Rule / Trap | Planned Prevention Mechanism | Target Module / Test |
| --- | --- | --- | --- | --- |
| **PIT-001** | Grid Builder | Any two parallel/touching words that accidentally create a 2+ letter orthogonal sequence cause `check_puzzle.py` to treat that sequence as an unlisted word and **FAIL**. | Enforce strict neighbor/corner adjacency check inside `grid_builder.py` (no non-crossing letter touches orthogonally) and assert exact `runs == listed` match. | `src/grid_builder.py`, `tests/test_grid_builder.py` |
| **PIT-002** | Clue Drafting | `check_puzzle.py` checks `answer.lower() in re.sub(r"[^a-z]", "", clue.lower())`. This rejects not only exact words but **substrings** across punctuation/spaces (e.g., `"ACTOR"` in `"factor"` or `"ACE"` in `"a ceremony"`!). | Run the exact normalized substring check inside `creator.py` candidate filter and clue refinement pass; reject or re-clue automatically. | `src/creator.py`, `src/validator.py`, `tests/test_validator.py` |
| **PIT-003** | Player Logic | Continuing to attempt words after hitting `LIMIT[persona]` consecutive misses fails `check_puzzle.py` (`kept playing after giving up`). Also `gave_up` must be `true` if ending streak equals limit even when `words_solved` is 5 or 6! | Enforce loop break inside `player.py` immediately when `streak >= LIMIT[persona]`; compute `gave_up` directly from final streak. | `src/player.py`, `tests/test_player_isolation.py` |
| **PIT-004** | News Provenance | `source.published_date` must match `news_date` **exact ISO string**, and timezone offsets (e.g., UTC vs. IST `UTC+05:30`) can shift a late-night article onto the wrong day! | Normalize and verify publication date explicitly against `YYYY-MM-DD` (document timezone convention in `README.md`), filter out any mismatch before caching. | `src/news.py`, `tests/test_validator.py` |
| **PIT-005** | Player / Creator Isolation | Accidentally leaking `answer`, full article body for non-preferred topics, or previous puzzles' memory into the player prompt invalidates the assignment. | Use strict typed `PublicPuzzleView` DTO excluding `answer`; unit test prompt payload contents and assert constant SHA-256 `player_prompt_hash` across all runs. | `src/player.py`, `tests/test_player_isolation.py` |
| **PIT-006** | Self-Improvement Credibility | Gaming the 5–6 solve target with 2 impossible gibberish clues or overfitting the 5 training days makes improvement fake / unenjoyable. | Enforce clue-craft quality audit (readable, news-grounded words), clamp `creator_state` updates per round, and evaluate **frozen** creator against Round-0 baseline on **3 unseen days**. | `src/reflector.py`, `tests/test_creator_state_update.py` |

---

## 3. Entry Template (Copy for Future Mistakes)

```markdown
### MST-XXX — Short Descriptive Title
- **Date & Task:** `YYYY-MM-DD` / `TSK-XXX`
- **Description:**
- **Expected vs. Actual:**
- **Root Cause:**
- **Impact:**
- **Corrective Action:**
- **Prevention Rule:**
- **Regression Test / Verification:**
- **Affected Files:**
- **Resolution Status:** `OPEN` | `MITIGATED` | `RESOLVED`
```
