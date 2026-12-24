# Task 1, practice comparison with the reviewer version

"adaptive" now means: the simple agent writes a draft, a reviewer looks for gaps, helpers close them (at the same time
if they do not need each other). The earlier version, which planned first, is in [../task1](../task1/README.md).

- Few runs, so small differences can be luck. Same model, tools, rules and limit (20 AI calls) for all systems.
- The question "new" and its checks were saved to git (commit b39317d) before this version was written or run.
- The reviewer and the helpers never see the checks. A test makes sure that the agent files do not mention them.
- "Draft before the review" and "Final answer" are from the same run, so this pair shows what the review itself added.

| Request | System | Run | Draft before the review | Final answer | Helpers | AI calls | Seconds | Cost |
|---|---|---|---|---|---|---|---|---|
| simple | [single](simple_single_1.json) | 1 | - | 3 of 3 | 0 | 5 | 7 | 0.0014 |
| simple | [adaptive](simple_adaptive_1.json) | 1 | 3 of 3 | 3 of 3 | 0 | 6 | 11 | 0.0017 |
| unfamiliar | [single](unfamiliar_single_1.json) | 1 | - | 5 of 6 | 0 | 8 | 12 | 0.0055 |
| unfamiliar | [adaptive](unfamiliar_adaptive_1.json) | 1 | 6 of 6 | 6 of 6 | 0 | 12 | 17 | 0.0142 |
| brief | [single](brief_single_1.json) | 1 | - | 13 of 14 | 0 | 6 | 16 | 0.0040 |
| brief | [single](brief_single_2.json) | 2 | - | 14 of 14 | 0 | 6 | 15 | 0.0045 |
| brief | [adaptive](brief_adaptive_1.json) | 1 | 13 of 14 | 13 of 14 | 1 | 13 | 37 | 0.0106 |
| brief | [adaptive](brief_adaptive_2.json) | 2 | 13 of 14 | 14 of 14 | 2 | 18 | 40 | 0.0118 |
| new | [single](new_single_1.json) | 1 | - | 0 of 6 | 0 | 2 | 4 | 0.0005 |
| new | [single](new_single_2.json) | 2 | - | 4 of 6 | 0 | 8 | 14 | 0.0061 |
| new | [adaptive](new_adaptive_1.json) | 1 | 0 of 6 | 4 of 6 | 1 | 11 | 26 | 0.0075 |
| new | [adaptive](new_adaptive_2.json) | 2 | 4 of 6 | 4 of 6 | 1 | 16 | 35 | 0.0118 |
| new | [fixed](new_fixed_1.json) | 1 | - | 4 of 6 | 0 | 17 | 37 | 0.0133 |

| The same 6 runs each | Checks passed | AI calls | Seconds | Cost |
|---|---|---|---|---|
| single | 39 of 49 | 35 | 67 | 0.0219 |
| adaptive | 44 of 49 | 76 | 166 | 0.0576 |

## What we learned

1. The review added 5 checks (39 before, 44 after) and never lost one. But 4 of them come from one run of "new":
   the draft misunderstood our words "for another client" and did not search at all. The wording was partly our fault.
2. On the two easy questions the reviewer found no gap and sent nobody: one extra AI call.
3. It cost about 2.6 times as much as the simple agent and took about 2.5 times as long.
4. It can miss a gap. In brief run 1 it judged that the unopened judgment (Kalathia) was not clearly relevant.
5. It cannot see what the search never returned. No search of any system returned Jai Dev Gupta, so nobody found it.
6. In brief run 2 two helpers worked at the same time. One of them repaired a saved fact that mixed both parties' claims.

## Correction, 24 December: the list for "new" was incomplete

Six judgments in the library fit the back wages question, but our list had only three. The scores above used the short
list and stay as they are. The same saved answers, marked with the full list (12 points, `experiments/task1.py`):

| Run | Full list |
|---|---|
| single, run 1 | 0 of 12 |
| single, run 2 | 6 of 12 |
| adaptive, run 1 | 6 of 12 |
| adaptive, run 2 | 4 of 12 |
| fixed, run 1 | 6 of 12 |
