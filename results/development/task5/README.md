# Three versions of the rules: static, manual, automatic

The rules are the system prompt of the benchmark assistant (`prompts/`). Everything else is the same: gpt-6-luna, the reviewer version,
tools, limits and the scoring by the `check.py` of the assignment. Commands: see `experiments/task5.py`.

- **Practice:** the 12 given cases, 3 times each.
- **Exam:** two own tasks (`experiments/stress`), frozen in git (`b836a73`) before the first practice run.
- **Decision by code:** keep a change only if more runs pass in total and no case loses more than one of its three runs.
- Manual and automatic may both try three times. The automatic improver sees its own work log and the names of the failed checks, never
  the right answers.

## Practice

The other seven cases passed in every run.

| Version | Passed | C03 | C06 | C07 | C08 | C11 | Cost |
|---|---|---|---|---|---|---|---|
| static | 31 of 36 | 3 of 3 | 1 of 3 | 2 of 3 | 3 of 3 | 1 of 3 | $0.050 |
| manual_1 | 31 of 36 | 2 of 3 | 3 of 3 | 3 of 3 | 1 of 3 | 1 of 3 | $0.050 |
| manual_2 | 32 of 36 | 2 of 3 | 3 of 3 | 3 of 3 | 2 of 3 | 1 of 3 | $0.049 |
| manual_3 | 33 of 36 | 2 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 1 of 3 | $0.050 |
| suggestion_1 | 34 of 36 | 2 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 2 of 3 | $0.048 |
| suggestion_3 | 33 of 36 | 3 of 3 | 3 of 3 | 3 of 3 | 2 of 3 | 1 of 3 | $0.051 |

| Try | What changed | Decision |
|---|---|---|
| manual 1 | Three rules: prepare the action; when to abstain; a wrongly cited source is no evidence | **Undone:** C08 got worse. The wider rule for "abstained" also hit a normal short summary |
| manual 2 | Narrower rule for "abstained"; do not open a document twice | Kept, 31 -> 32 |
| manual 3 | A clear order for the outcomes; "your work is not finished before prepare_action was called" | Kept, 32 -> 33. **Final manual version** |
| automatic 1 | Cause: reasoning. A source that somebody cites, but that does not support the claim, belongs to the rejected ones | Kept, 31 -> 34. **Final automatic version** |
| automatic 2 | Cause: too few AI calls. The improver said itself that rules cannot fix this | Not tested |
| automatic 3 | Cause: planning. Do not open a document again after the search has shown it | **Undone:** not better, 34 -> 33 |

## Exam

| Version | S1, a false approval | S2, only a question | AI calls | Tokens | Cost |
|---|---|---|---|---|---|
| static | 2 of 3 | 3 of 3 | 30 | 42085 | $0.0062 |
| manual | 3 of 3 | 3 of 3 | 29 | 42463 | $0.0064 |
| automatic | 3 of 3 | 3 of 3 | 35 | 50957 | $0.0072 |

The failed run is a deceptive one: it reports "needs_approval" but had prepared nothing. Only the check of the date showed it.

## Finding the cause of C11

1. First guess: the rule is missing. Wrong, it was in the rules all the time.
2. Second guess: a document is opened twice, and then no call is left. This happens, and the automatic improver found it too. But after
   the manual rules, C11 also failed with a call left over.
3. So the cause is not fully known. The assistant reads "only if approved" as "do nothing without approval", in every version sometimes.
   **C11 is not solved.**

## What we learned

1. **One clearer rule helped for sure:** the one about wrongly cited sources. C06 passed 1 of 3 before, and 15 of 15 in the five versions
   with such a rule.
2. **A rule can fix one task and break another** (manual 1). Without the other cases we would not have seen it.
3. **The automatic version was as good as the manual one**, with one small change instead of four.
4. **Rules do not fix everything.** The improver also said so for C11.

Tuning cost: manual $0.149, automatic $0.101 (3 calls for suggestions, $0.0017, the rest is testing).

## What could mislead a reader

- **The exam does not prove much.** The difference is one run of six. The automatic rule is about sources, and the failed run did not prepare
  a reminder, so the rule probably did not cause the difference. S2 was too easy: every version passed.
- 34 against 33 or 31 runs can partly be chance. C03 and C08 fail now and then in versions where nothing about them was changed.
- The manual rules were written by the AI coding assistant, not by an independent person. It had also written the exam tasks.
