# Experiment Design & Scientific Evaluation Protocol

> Goal: Test honestly whether **Creator V5 (after 5 autonomous gameplay-driven rounds)** achieves better balanced difficulty (`5–6` words solved per persona) than **Baseline Creator V0** on **unseen news days**, without data leakage, overfitting, or cheating.

---

## 1. Primary Loss & Metrics

Per the Master Specification:

$$\text{persona\_loss}(s) = \max(0,\; 5 - s,\; s - 6)$$

$$\text{total\_loss} = \sum_{p \in \{\text{sports},\, \text{entertainment},\, \text{current\_affairs}\}} \text{persona\_loss}(s_p)$$

- `s ∈ {5, 6}` → `persona_loss = 0` (**target difficulty**)
- `s = 4` or `s = 7` → `persona_loss = 1`
- `s = 0` → `persona_loss = 5` (severe under-solve)
- Perfect puzzle → `total_loss = 0` (3/3 personas in target band)

### Secondary Diagnostic Metrics (Never Replace Primary Metric)
1. **Personas in target band** (`0..3` per puzzle; `0..9` across 3 final puzzles).
2. **Mean & Worst-Persona Loss** (catches cases where two personas hit `5` while one hits `0`!).
3. **Premature Give-Up Rate:** fraction of persona plays with `gave_up == true` AND `words_solved < 5`.
4. **Structural Validity Rate:** `%` passing unmodified `check_puzzle.py` (must be **100%**).
5. **Evidence Grounding Rate:** `%` of words whose `evidence` quote appears verbatim in the source article body/headline (target **100%**).
6. **Craft / Enjoyability Metrics:** avg clue length (words), crossing count, topic balance, unique sources, zero generic/answer-leak flags.
7. **Cost & Latency:** LLM calls, input/output tokens, estimated USD, wall-clock seconds.

---

## 2. Date Splits & Data-Leakage Firewall

We require **3 completely disjoint date sets**:

| Split | Purpose | Count | Rule |
| --- | --- | --- | --- |
| **Dev / Fixture Split** | Offline unit tests, mock E2E tests, 1-day smoke test (`TSK-012`) | 1–2 synthetic fixtures + 1 dev date | Never counted as official training round or final evaluation! |
| **Official Training Split (`T1..T5`)** | One-command autonomous 5-round self-improvement loop | **5 distinct calendar days** | Disjoint from Dev & Final splits. No manual edits between `T1` and `T5`. |
| **Held-Out Final Split (`F1..F3`)** | Frozen evaluation (`final-1.json`, `final-2.json`, `final-3.json`) + `V0` baseline ablation | **3 distinct unseen calendar days** | **Must include `submission_date - 1 day`** (e.g., `2026-12-30` if submitting `2026-12-31`). Never inspected during dev or training! |

*(Exact calendar dates will be locked in `run_manifest.json` after user confirms `OQ-003` and Guardian news availability is verified.)*

---

## 3. Experimental Controls

1. **Frozen Player Identity:** Single Python implementation + fixed persona prompts + fixed deterministic solving policy. Record `player_prompt_sha256` and `player_config_sha256` in every round & evaluation manifest; assert equality across all 5 training + 3 final + 3 baseline runs.
2. **Same News Corpora (Paired Comparison):** Cache `data/news/YYYY-MM-DD.json` once before running `V0` vs `V5` on `F1..F3`. Both creators see the **exact same articles** for each held-out date.
3. **Controlled Model Settings:** Same LLM provider, model ID, `temperature` (e.g., `0.0` for player for minimum variance; fixed low value e.g. `0.2–0.3` for creator), and max tokens across `V0` and `V5`.
4. **No Checkpoint Cherry-Picking:** `final-1..3.json` MUST use **`CreatorState V5`** (the exact state emitted at the end of Round 5) — never pick `V3` just because it scored better on `F1..F3`!
5. **No Score-Based Rerolls:** Retry budgets apply **only** to operational/API/schema/grid-validity failures, never because gameplay scores missed `[5, 6]`.
6. **Code & Config Hashing:** Record git commit SHA (or source tree SHA-256) and `config` hash inside `run_manifest.json`. If a critical bug forces a code edit mid-training, **invalidate that run ID** and restart all 5 rounds fresh.

---

## 4. Planned Ablation & Causal Verification

1. **Causal Learning Check (Unit / Integration):**
   - Given the same cached news corpus and mocked gameplay showing `sports_fan` under-solving (`2/8`), confirm `CreatorState` updates increase sports/headline-accessible weight and decrease clue difficulty, and confirm the **next** candidate ranking measurably changes (with zero human edits).
2. **Paired Held-Out Comparison (`V0` vs `V5` on `F1..F3`):**
   - Report raw per-persona scores `(sports, ent, ca)` for each of `F1, F2, F3` under both `V0` and `V5`.
   - Report `total_loss` per date, mean loss, total in-band count (`x/9`), and absolute improvement `mean_loss(V0) - mean_loss(V5)`.
   - Percentage reduction computed **only when `mean_loss(V0) > 0`** (avoid divide-by-zero!).
3. **Optional Repeatability Check (Within Budget):**
   - Because LLM generation/solving is slightly nondeterministic even at `temperature=0`, if API budget allows we can repeat the `V0` vs `V5` player pass `2–3×` on the same generated puzzles (measuring player variance separately from creator quality). Clearly mark as secondary diagnostic!

---

## 5. Statistical Limitations (Must Be Reported Honestly in 1-Pager)

- **Small Sample Size:** `n = 5` training days (`15` persona plays) and `n = 3` held-out final days (`9` persona plays). A difference of 1–2 words per puzzle can easily arise from **day-to-day news difficulty variance** or LLM nondeterminism, so we **must NOT claim formal statistical significance** unless an appropriate paired test supports it (unlikely at `n = 3`!).
- **LLM Player ≠ Human Reader:** LLMs hold massive pretrained world knowledge (can sometimes solve "headline-only" words from prior memory or phrasing cues) yet lack human intuition for puns, cultural tone, and partial crossword pattern spotting.
- **Noisy Single-Attempt Order Sensitivity:** Because `sports_fan` gives up after only **3 consecutive misses**, the fixed attempt order creates non-linear cliffs (`0/8` vs `5/8` if two hard clues happen to cluster together).
