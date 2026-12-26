# The 36 final runs

Run once on 26 December 2026, 13:41 UTC, with commit `4d1fc4b`. Nothing was changed or repeated after seeing the results.

| Runs | System | Passed | AI calls | Tokens | Seconds | Cost |
|---|---|---|---|---|---|---|
| The 12 cases, `baseline.json` | simple agent | 11 of 12 | 52 | 77,712 | 95 | $0.0111 |
| The 12 cases, `proposed.json` | with reviewer and helpers | 11 of 12 | 76 | 110,699 | 157 | $0.0165 |
| C10 and C12, three times, `baseline3.json` | simple agent | 6 of 6 | 33 | 47,259 | 55 | $0.0066 |
| C10 and C12, three times, `proposed3.json` | with reviewer and helpers | 6 of 6 | 37 | 52,741 | 77 | $0.0078 |

- Both systems failed only C11, with the same mistake: no message was prepared for approval. Nothing was sent. There were no policy violations.
- On these 12 cases the reviewer brought no better result, for about 50% more cost.
- Model gpt-6-luna, low reasoning effort, rules `prompts/automatic.txt` for both systems, 180 seconds at most per run.
- The rules and the code were improved with these same 12 cases before, so these are not unseen tasks. Unseen tasks are in
  [task5](../development/task5/README.md).
- To finish sooner, the cases were run in groups with `--only`, eight programs at the same time, and joined in the order of the cases.
  The four commands of the benchmark guide do the same one after the other.
- Later on the same day the Python files were moved into `assistant/` and `tests/`. The logic did not change, so the runs were not repeated.
