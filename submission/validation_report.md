# Official Validation Report

- **Submission Date:** `2027-01-01` (IST / UTC)
- **Official Checker:** `crossword-assignment/check_puzzle.py` (unmodified)
- **Exactly 3 Official Final Puzzles (`submission/`):**
  1. `final-1.json` — `2026-12-14` (`official-v2` frozen `V5`, `sports_fan=6/8`, `entertainment_fan=7/8`, `current_affairs_fan=6/8`, `loss=1`)
  2. `final-2.json` — `2026-12-15` (`official-v2` frozen `V5`, `sports_fan=4/8*`, `entertainment_fan=4/8`, `current_affairs_fan=6/8`, `loss=2`)
  3. `final-3.json` — **`2026-12-31`** (`official-v2` frozen `V5`, **day before `2027-01-01` submission**, `sports_fan=7/8`, `entertainment_fan=7/8`, `current_affairs_fan=7/8`, `loss=3`, `player_prompt_sha256=661c4e0ebbf54fb9...`)
- **Status:** **`PASS` × 3** (`exit code 0`)

## Verbatim `check_puzzle.py` Output
```text
PASS submission/final-1.json
PASS submission/final-2.json
PASS submission/final-3.json
```

## Archived Controlled-Ablation Reference (Not Attached as a 4th Final Puzzle)
- `experiments/official-v2/final-3_unseen_2026-12-16.json` (`2026-12-16`, `6/5/7`, `loss=2.50±1.50` across `2×` passes) — preserved intact so `technical_report.pdf` and `ablation_v0_vs_v5.json` (`2026-12-14..16` paired `V0` vs `V5` ablation) remain 100% reproducible and verbatim.
- `experiments/official-v2/supplementary_day_before_2026-12-30.json` (`2026-12-30`, `7/6/6`, `loss=1`) — preserved in archive.
