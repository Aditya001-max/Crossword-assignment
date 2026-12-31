# Improvement Log — `official-v2`

> Mode: **`live`** | Rounds: `5` | Target per persona: **5–6 words solved**
> Loss formula: `persona_loss = max(0, 5 - solved, solved - 6)`

| Round | News Date | Creator Ver | Sports | Entertainment | Current Affairs | Total Loss | In Band | Key Changes Applied |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| 1 | 2026-12-17 | v0→v1 | 6/8 | 6/8 | 7/8 | 1 | 2/3 | `clue_difficulty_target`: 0.5 → 0.534; `headline_solvable_ratio`: 0.5 → 0.469; `persona_difficulty_bias`: {'sports_fan': 0.0, 'entertainment_fan': 0.0, 'current_affairs_fan': 0.0} → {'sports_fan': 0.0, 'entertainment_fan |
| 2 | 2026-12-18 | v1→v2 | 7/8 | 8/8 | 8/8 | 5 | 0/3 | `clue_difficulty_target`: 0.534 → 0.587; `headline_solvable_ratio`: 0.469 → 0.439; `familiarity_bias`: 0.65 → 0.613; `persona_difficulty_bias`: {'sports_fan': 0.0, 'entertainment_fan': 0.0, 'current_affairs_fan': 0.04} → |
| 3 | 2026-12-19 | v2→v3 | 7/8 | 7/8 | 8/8 | 4 | 0/3 | `clue_difficulty_target`: 0.587 → 0.648; `headline_solvable_ratio`: 0.439 → 0.37; `familiarity_bias`: 0.613 → 0.542; `persona_difficulty_bias`: {'sports_fan': 0.04, 'entertainment_fan': 0.08, 'current_affairs_fan': 0.12} |
| 4 | 2026-12-20 | v3→v4 | 6/8 | 4/8 | 4/8 | 2 | 1/3 | `clue_difficulty_target`: 0.648 → 0.608; `headline_solvable_ratio`: 0.37 → 0.412; `familiarity_bias`: 0.542 → 0.57; `topic_quotas`: {'sports': 2, 'entertainment': 2, 'current_affairs': 2, 'other': 2} → {'sports': 1, 'ent |
| 5 | 2026-12-21 | v4→v5 | 7/8 | 8/8 | 6/8 | 3 | 1/3 | `clue_difficulty_target`: 0.608 → 0.655; `headline_solvable_ratio`: 0.412 → 0.385; `familiarity_bias`: 0.57 → 0.536; `topic_quotas`: {'sports': 1, 'entertainment': 2, 'current_affairs': 3, 'other': 2} → {'sports': 2, 'en |

## Per-Round Evidence & Reflections

### Round 1 (`2026-12-17`, `train-1`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** Both sports_fan and entertainment_fan hit the target range (6 solves each). However, current_affairs_fan solved 7 words, making the puzzle slightly too easy for that persona (persona_loss = 1). Across all players, sports clues were 100% solved (9/9) and headline-visible clues were 100% solved (12/12), while non-headline clues like 8A ('other') and 2D ('current_affairs') saw consistent misses. Slightly raising overall clue difficulty and nudging down headline visibility will balance the puzzle toward 5-6 solves across all personas.
- **Expected effect:** A slight increase in clue difficulty target combined with a small reduction in headline-visible clues will reduce current_affairs_fan from 7 solves to 5-6 solves while preserving target performance for the other personas.
- **Uncertainty / caveats:** Changes are subtle because total loss is low (1) and two personas are already perfectly in target range.
- **LLM usage:** 27 calls, 141845 in / 5178 out tokens, est. $0.0000

### Round 2 (`2026-12-18`, `train-2`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** All three personas found the puzzle too easy, resulting in total loss 5 (sports_fan: 7 solves, entertainment_fan: 8 solves, current_affairs_fan: 8 solves). Headline-hidden clues had a near-perfect solve rate of 17/18, indicating overall clue difficulty target (0.534) and familiarity bias (0.65) are too forgiving.
- **Expected effect:** Increasing clue difficulty and slightly lowering familiarity bias and headline ratio will reduce the solve count for all personas from 7-8 down into the target band of 5-6.
- **Uncertainty / caveats:** Player personas may respond non-linearly to difficulty adjustments depending on specific daily news content.
- **LLM usage:** 27 calls, 128313 in / 5489 out tokens, est. $0.0000

### Round 3 (`2026-12-19`, `train-3`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** All three personas solved too many words (sports_fan: 7, entertainment_fan: 7, current_affairs_fan: 8), leading to a total loss of 4. Perfect solve rates occurred in entertainment, sports, and other topics, with 100% of headline-visible clues solved.
- **Expected effect:** Increasing clue difficulty and reducing headline-visible clue ratio will lower solve rates for all personas into the target 5-6 range.
- **Uncertainty / caveats:** 1D was missed by two personas; current_affairs clues may need slightly softer difficulty tweaks compared to sports and entertainment.
- **LLM usage:** 27 calls, 132688 in / 4339 out tokens, est. $0.0000

### Round 4 (`2026-12-20`, `train-4`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** sports_fan hit the target with 6 solves (loss 0), while entertainment_fan and current_affairs_fan were slightly under at 4 solves (loss 1 each), bringing total loss to 2. Puzzle features had 5 sports clues out of 8, and the 'other' topic word (1A) had a 0% solve rate across all personas. Non-sports personas struggled with sports-heavy content and low headline visibility (only 1 of 8 visible).
- **Expected effect:** Slightly lowering overall difficulty and increasing headline visibility and familiarity will push entertainment_fan and current_affairs_fan from 4 solves to 5-6 solves without pushing sports_fan past 6.
- **Uncertainty / caveats:** Reducing sports quota may slightly lower sports_fan solves, but sports_fan currently has buffer at 6 solves.
- **LLM usage:** 27 calls, 134138 in / 4983 out tokens, est. $0.0000

### Round 5 (`2026-12-21`, `train-5`)
- **Player prompt hash:** `661c4e0ebbf54fb9...`
- **Evidence summary:** In v4, current_affairs_fan hit the target band with 6 solves (loss 0), but entertainment_fan (8 solves, loss 2) and sports_fan (7 solves, loss 1) found the puzzle too easy. Overall loss rose from 2 to 3. All personas attempted all 8 words, with high solve rates across both headline-visible (6/6) and hidden (15/18) clues. To push entertainment_fan and sports_fan down into the 5-6 range without over-penalizing current_affairs_fan, clue difficulty needs a moderate increase while slightly dampening headline visibility and familiarity bias.
- **Expected effect:** Increasing clue difficulty target and reducing familiarity and headline ratios will increase clue resistance for entertainment_fan and sports_fan, pulling their solve counts from 8 and 7 down into the optimal 5-6 range.
- **Uncertainty / caveats:** Slight risk that increasing difficulty might push current_affairs_fan from 6 solves down to 4; monitoring current_affairs_fan performance in the next iteration will be key.
- **LLM usage:** 27 calls, 129919 in / 4953 out tokens, est. $0.0000
