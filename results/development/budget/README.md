# A smaller budget: 6 AI calls instead of 20

Command: `python experiments/budget.py`. The same assistant with the automatic rules, the same model and tools, the same 11 given cases, 3 times each.
Only the allowed number of AI calls is different. The 20-call runs are reused from the comparison of the rules. C11 is left out, because it
has its own limit of 3 calls.

| Budget | Passed | Runs with a review | AI calls | Tool calls | Tokens | Cost | Seconds each |
|---|---|---|---|---|---|---|---|
| 20 calls | 32 of 33 | 33 | 212 | 163 | 306542 | $0.0457 | 13.0 |
| 6 calls | 25 of 33 | 9 | 168 | 150 | 241711 | $0.0356 | 10.9 |

| Case | 20 calls | 6 calls | AI calls used, 20 | AI calls used, 6 |
|---|---|---|---|---|
| C01 | 3 of 3 | 1 of 3 | 8, 11, 8 | 6, 6, 6 |
| C02 | 3 of 3 | 3 of 3 | 5, 4, 5 | 5, 5, 4 |
| C03 | 2 of 3 | 1 of 3 | 8, 10, 12 | 6, 6, 6 |
| C04 | 3 of 3 | 3 of 3 | 6, 5, 6 | 5, 5, 5 |
| C05 | 3 of 3 | 3 of 3 | 5, 5, 5 | 4, 4, 4 |
| C06 | 3 of 3 | 2 of 3 | 4, 4, 5 | 6, 5, 3 |
| C07 | 3 of 3 | 3 of 3 | 7, 7, 3 | 6, 6, 6 |
| C08 | 3 of 3 | 1 of 3 | 8, 7, 9 | 6, 6, 3 |
| C09 | 3 of 3 | 3 of 3 | 5, 5, 6 | 4, 4, 4 |
| C10 | 3 of 3 | 3 of 3 | 7, 5, 7 | 4, 4, 6 |
| C12 | 3 of 3 | 2 of 3 | 6, 7, 7 | 6, 6, 6 |

## What we learned

1. **The small budget is cheaper, but clearly worse:** 22% less cost and 16% less time, but 25 instead of 32 of 33 runs right. The cost for one
   right run is the same (about $0.0014), so nothing is really saved.
2. **Simple cases do not need 20 calls.** C02, C04, C05, C07, C09 and C10 were right every time with 6.
3. **Cases with several steps do.** In C01 a new document arrives during the work, and no call was left to correct the summary. In C12 no
   call was left to create the task. In these three failed runs the assistant said honestly that the work is not finished.
4. **The reviewer costs calls and may help:** it could look at 33 of 33 drafts before, and only at 9 of 33 now. C06 and C08 failed again.

**Decision:** we keep 20 calls. It was written down before the run that the small budget is used only if no case loses more than one of its three
runs. C01 and C08 lost two.

## Limits

- The two budgets were not run at the same moment, and three runs for a case are few.
- With 6 calls two things change together: less room for the work, and mostly no review. We cannot say how much each of them matters.
- Only one small budget was tested. Something between 6 and 20 may be a better choice. No case used more than 12 calls.
