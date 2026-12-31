# Improvement Log — `official-v1`

> Mode: **`live`** | Rounds: `5` | Target per persona: **5–6 words solved**
> Loss formula: `persona_loss = max(0, 5 - solved, solved - 6)`

| Round | News Date | Creator Ver | Sports | Entertainment | Current Affairs | Total Loss | In Band | Key Changes Applied |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| 1 | 2026-12-23 | v0→v1 | 7/8 | 8/8 | 7/8 | 4 | 0/3 | `clue_difficulty_target`: 0.5 → 0.62; `headline_solvable_ratio`: 0.5 → 0.4; `familiarity_bias`: 0.65 → 0.55; `persona_difficulty_bias`: {'sports_fan': 0.0, 'entertainment_fan': 0.0, 'current_affairs_fan': 0.0} → {'sports |
| 2 | 2026-12-24 | v1→v2 | 7/8 | 8/8 | 7/8 | 4 | 0/3 | `clue_difficulty_target`: 0.62 → 0.74; `headline_solvable_ratio`: 0.4 → 0.3; `familiarity_bias`: 0.55 → 0.45; `persona_difficulty_bias`: {'sports_fan': 0.04, 'entertainment_fan': 0.08, 'current_affairs_fan': 0.04} → {'sp |
| 3 | 2026-12-25 | v2→v3 | 6/8 | 7/8 | 6/8 | 1 | 2/3 | `clue_difficulty_target`: 0.74 → 0.79; `familiarity_bias`: 0.45 → 0.5; `persona_difficulty_bias`: {'sports_fan': 0.08, 'entertainment_fan': 0.16, 'current_affairs_fan': 0.08} → {'sports_fan': 0.068, 'entertainment_fan':  |
| 4 | 2026-12-26 | v3→v4 | 8/8 | 6/8 | 8/8 | 4 | 1/3 | `clue_difficulty_target`: 0.79 → 0.89; `familiarity_bias`: 0.5 → 0.4; `persona_difficulty_bias`: {'sports_fan': 0.068, 'entertainment_fan': 0.2, 'current_affairs_fan': 0.068} → {'sports_fan': 0.148, 'entertainment_fan':  |
| 5 | 2026-12-27 | v4→v5 | 7/8 | 8/8 | 7/8 | 4 | 0/3 | `clue_difficulty_target`: 0.89 → 0.9; `headline_solvable_ratio`: 0.3 → 0.2; `familiarity_bias`: 0.4 → 0.3; `persona_difficulty_bias`: {'sports_fan': 0.148, 'entertainment_fan': 0.17, 'current_affairs_fan': 0.148} → {'spo |

## Per-Round Evidence & Reflections

### Round 1 (`2026-12-23`, `train-1`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** All three personas found the puzzle too easy (sports_fan: 7, entertainment_fan: 8, current_affairs_fan: 7). Headline-visible words had a 100% solve rate, and non-headline words were also solved at a very high rate (13/15). The only missed word across all games was 6A in the entertainment category.
- **Expected effect:** Increasing difficulty_delta while reducing headline visibility and familiarity bias will make clues slightly more challenging, lowering overall solve counts from 7-8 down into the target band of 5-6 solved words.
- **Uncertainty / caveats:** 6A was the sole miss; adjusting global difficulty parameters should calibrate all personas without causing premature give-ups.
- **LLM usage:** 27 calls, 130681 in / 4838 out tokens, est. $0.0000

### Round 2 (`2026-12-24`, `train-2`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** In puzzle v1, all three personas found the puzzle too easy (sports_fan: 7, current_affairs_fan: 7, entertainment_fan: 8), leading to a total loss of 4. Even with zero headline-visible words, the overall solve rate for hidden words was 22/24 (91.7%).
- **Expected effect:** Increasing clue difficulty target and framing clues more obliquely should reduce overall solve rates from 7-8 per persona down to the target 5-6 range.
- **Uncertainty / caveats:** Since headline visibility was already 0% in this puzzle and solve rates were still high, clue obscurity and phrasing are the primary drivers for difficulty.
- **LLM usage:** 27 calls, 129495 in / 4912 out tokens, est. $0.0000

### Round 3 (`2026-12-25`, `train-3`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** The puzzle performance improved significantly (total loss = 1). Both sports_fan (6/8) and current_affairs_fan (6/8) achieved the target solve range. However, entertainment_fan solved 7/8 words (too_easy), missing only 8A. Sports topic words (6D, 8A) proved disproportionately difficult across all personas (topic solve rate 1/6), while current_affairs, entertainment, and other topics were solved 100% of the time. To push entertainment_fan down into the 5-6 range without over-penalizing sports_fan, a very slight increase in general clue difficulty is needed alongside minor familiarization adjustments.
- **Expected effect:** Slightly increasing overall clue difficulty will help bring entertainment_fan down from 7 to 6 solved words, while boosting familiarity bias slightly ensures sports_fan and current_affairs_fan remain within the 5-6 target range.
- **Uncertainty / caveats:** Increasing clue difficulty might risk pushing sports_fan down to 4 solves if sports clues remain overly cryptic.
- **LLM usage:** 28 calls, 136334 in / 7569 out tokens, est. $0.0000

### Round 4 (`2026-12-26`, `train-4`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** In puzzle v3, entertainment_fan hit the target (6/8), but sports_fan (8/8) and current_affairs_fan (8/8) both solved all 8 words, making the puzzle too easy overall (total_loss=4). The overall solve rate across hidden headline clues was very high (22/24), indicating clues need to be slightly harder.
- **Expected effect:** Increasing difficulty_delta by 0.1 and lowering familiarity_bias by 0.1 will push sports_fan and current_affairs_fan into the 5-6 word target band while keeping entertainment_fan in band.
- **Uncertainty / caveats:** entertainment_fan is currently at 6 solves; raising difficulty slightly might drop them to 5, which remains within target.
- **LLM usage:** 27 calls, 131710 in / 3919 out tokens, est. $0.0000

### Round 5 (`2026-12-27`, `train-5`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** All three personas found the puzzle too easy (entertainment_fan solved 8/8; sports_fan and current_affairs_fan solved 7/8 each), yielding a total loss of 4. Clues were too transparent despite attempts to introduce wordplay, resulting in 22 total solves across 24 opportunities.
- **Expected effect:** Increasing clue difficulty and reducing headline visibility/familiarity bias will obfuscate direct factual giveaways, bringing persona solve counts down into the target 5-6 range.
- **Uncertainty / caveats:** Reducing direct named entities may disproportionately affect non-expert personas on off-topic clues, which needs monitoring.
- **LLM usage:** 27 calls, 130524 in / 4433 out tokens, est. $0.0000
