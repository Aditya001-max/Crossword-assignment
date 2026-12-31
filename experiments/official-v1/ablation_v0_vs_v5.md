# Paired Baseline vs. Learned Evaluation — `official-v1`

> Mode: **`live`** | Baseline: `v0` | Frozen Learned: `v5`
> Fixed Player Prompt SHA-256: `661c4e0ebbf54fb9...`

| Unseen Date | Puzzle ID | V0 Scores (S / E / CA) | V0 Loss | V0 In Band | V5 Scores (S / E / CA) | V5 Loss | V5 In Band |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 2026-12-28 | `final-1` | 8 / 8 / 7 | 5 | 0/3 | 6 / 7 / 6 | 1 | 2/3 |
| 2026-12-29 | `final-2` | 7 / 7 / 8 | 4 | 0/3 | 8 / 8 / 8 | 6 | 0/3 |
| 2026-12-30 | `final-3` | 7 / 8 / 7 | 4 | 0/3 | 8 / 6 / 8 | 4 | 1/3 |

## Aggregate Summary
- **Mean total loss per puzzle:** V0 = **`4.33`** → V5 = **`3.67`** (delta = **`+0.67`**, +15.4%)
- **Persona-puzzle slots in target band `[5, 6]`:** V0 = **`0/9`** → V5 = **`3/9`**
- **LLM usage:** 156 calls, 776371 in / 24362 out tokens, est. `$0.0000`

> **Statistical caveat:** With only 3 held-out days (9 persona-puzzle pairs), day-to-day news variance and LLM nondeterminism are substantial. Do **not** claim formal statistical significance from n=3 alone.
