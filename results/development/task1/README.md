# Task 1, practice comparison: three ways to organise the work

Practice runs, one per cell, so small differences can be luck. The final runs come later.

- **single**: one AI in a loop, no plan. It may ask for several tools at once.
- **fixed**: always the same four steps, one after the other.
- **adaptive**: the AI writes a plan, independent steps run together, and the plan may change.
- Same model (gpt-6-luna, low effort), tools, rules, documents and limit (20 AI calls) for all three.
- What we expected before the runs: the adaptive plan costs more on small requests and gives a better brief.
- The checks look for facts we found in the documents ourselves. They are in `experiments/task1.py` and were written
  before the first run. "Useful" selections were listed there too. "Repeated" means the same tool with the same input.

| Request | System | Checks passed | AI calls | Seconds | Cost | Input tokens | Tool calls repeated | Useful / all selections |
|---|---|---|---|---|---|---|---|---|
| simple | [single](simple_single_1.json) | 3 of 3 | 5 | 7 | 0.0013 | 9707 | 0 | 5 / 5 |
| simple | [fixed](simple_fixed_1.json) | 3 of 3 | 18 | 44 | 0.0104 | 73312 | 4 | 9 / 16 |
| simple | [adaptive](simple_adaptive_1.json) | 3 of 3 | 6 | 11 | 0.0016 | 11130 | 0 | 5 / 5 |
| unfamiliar | [single](unfamiliar_single_1.json) | 6 of 6 | 8 | 13 | 0.0050 | 38078 | 0 | 7 / 7 |
| unfamiliar | [fixed](unfamiliar_fixed_1.json) | 6 of 6 | 19 | 35 | 0.0123 | 88452 | 6 | 18 / 22 |
| unfamiliar | [adaptive](unfamiliar_adaptive_1.json) | 6 of 6 | 14 | 26 | 0.0173 | 134675 | 0 | 11 / 12 |
| brief | [single](brief_single_1.json) | 13 of 14 (missing: Kalathia) | 6 | 17 | 0.0045 | 30791 | 0 | 10 / 14 |
| brief | [fixed](brief_fixed_1.json) | 13 of 14 (missing: third authority) | 17 | 57 | 0.0145 | 96495 | 4 | 23 / 27 |
| brief | [adaptive](brief_adaptive_1.json) | 12 of 14 (missing: Kalathia, third authority) | 11 | 34 | 0.0081 | 51971 | 1 | 14 / 15 |

| All three requests | Checks passed | AI calls | Seconds | Cost |
|---|---|---|---|---|
| single | 22 of 23 | 19 | 37 | 0.0109 |
| fixed | 22 of 23 | 54 | 136 | 0.0371 |
| adaptive | 21 of 23 | 31 | 71 | 0.0270 |

## What we learned

The expectation was wrong: planning did not give a better brief here.

1. The single agent already works in parallel: it opened three judgments in one move.
2. In the adaptive brief, the second step waited for the first, so nothing ran at the same time. The second worker also
   opened both client documents again.
3. The adaptive worker went deeply into one judgment (Boghara). The single agent used three. No system used all four
   judgments of the library that deal with such certificates.
4. For the unfamiliar request the plan was one step, so the difference (14 calls against 8) comes from the AI choosing
   differently from run to run, not only from planning.
