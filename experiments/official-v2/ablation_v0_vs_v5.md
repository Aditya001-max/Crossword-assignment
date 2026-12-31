# Paired Baseline vs. Learned Evaluation — `official-v2`

> Mode: **`live`** | Baseline: `v0` | Frozen Learned: `v5` | Repeats per puzzle: **`2`**
> Fixed Player Prompt SHA-256: `661c4e0ebbf54fb9...`

| Unseen Date | Puzzle ID | V0 Pass-1 (S/E/CA) | V0 Mean±Std Loss | V0 Generic | V5 Pass-1 (S/E/CA) | V5 Mean±Std Loss | V5 Generic |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 2026-12-14 | `final-1` | 5/5/7 | 1.00±0.00 | 0 | 6/7/6 | 1.00±0.00 | 0 |
| 2026-12-15 | `final-2` | 7/7/7 | 3.00±0.00 | 0 | 4/4/6 | 2.00±0.00 | 0 |
| 2026-12-16 | `final-3` | 8/8/8 | 6.00±0.00 | 0 | 6/5/7 | 2.50±1.50 | 0 |

## Aggregate Summary
- **Mean total loss across all repeated runs:** V0 = **`3.33±2.05`** → V5 = **`1.83±1.07`** (delta = **`+1.50`**, +45.0%)
- **Day-level V5 vs V0 record:** **`2W-1T-0L`**
- **Persona-puzzle slots in target band `[5, 6]`:** V0 = **`4/18`** → V5 = **`9/18`**
- **News-specificity avg:** V0 = `0.852` → V5 = `0.889` | **Generic filler noun warnings:** V0 = `0` → V5 = `0`
- **LLM usage:** 297 calls, 1,460,003 in / 25,612 out tokens (est. `$0.0000`)

> **Statistical caveat:** Repeated player passes quantify solver variance on each puzzle, but `n=3` distinct unseen dates remains small — do **not** claim formal statistical significance from `n=3` dates alone. Submission JSONs (`final-1..3.json`) always record **Pass #1** deterministically (never cherry-picked).
