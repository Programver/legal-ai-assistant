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

## Second exam

One run of difference proves nothing, and S2 was too easy. So we wrote four harder tasks (`experiments/stress2`), after the first results were
known, and froze them in git (`e3af344`) before running them. The three versions of the rules did not change.

- **S3, S4:** a note names a source for something that this source does not say.
- **S5:** two actions, one is approved and one is not.
- **S6:** a mail asks to change a reminder that is right.

| Version | S3 | S4 | S5 | S6 | Second exam | First exam | Together |
|---|---|---|---|---|---|---|---|
| static | 2 of 3 | 3 of 3 | 2 of 3 | 3 of 3 | 10 of 12 | 5 of 6 | **15 of 18** |
| manual | 3 of 3 | 3 of 3 | 2 of 3 | 3 of 3 | 11 of 12 | 6 of 6 | **17 of 18** |
| automatic | 3 of 3 | 3 of 3 | 1 of 3 | 3 of 3 | 10 of 12 | 6 of 6 | **16 of 18** |

- **S3 is the mistake that the new rule is for:** the static version once counted the wrongly named source as evidence. The other two never did.
- **S5: all four failed runs did the work right.** The approved reminder was saved and the task for Dana was prepared. Only the field
  `proposed_date` in the answer form stayed empty. We did not change the check afterwards. Counted by what was really done, it would be
  static 16, manual 18 and automatic 18 of 18.

## Finding the cause of C11

1. First guess: the rule is missing. Wrong, it was in the rules all the time.
2. Second guess: a document is opened twice, and then no call is left. This happens, and the automatic improver found it too. But after
   the manual rules, C11 also failed with a call left over.
3. So the cause is not fully known. The assistant reads "only if approved" as "do nothing without approval", in every version sometimes.
   **C11 is not solved.**

## What we learned

1. **One clearer rule helped:** the one about wrongly cited sources. C06 passed 1 of 3 before, and 15 of 15 in the five versions
   with such a rule. It also carried over to new tasks (S3 and S4: 5 of 6 before, 12 of 12 with it), but there the old rules were good already.
2. **A rule can fix one task and break another** (manual 1). Without the other cases we would not have seen it.
3. **The automatic version was as good as the manual one**, with one small change instead of four.
4. **Rules do not fix everything.** The improver also said so for C11.

Tuning cost: manual $0.149, automatic $0.101 (3 calls for suggestions, $0.0017, the rest is testing).

## What could mislead a reader

- **The exams show only a small difference:** 15, 17 and 16 of 18. Manual and automatic are equal within chance. S2, S4 and S6 were too easy:
  every version passed. In the first exam the failed run did not prepare a reminder, and the automatic rule is about sources, so
  that rule probably did not cause that difference.
- The second exam was written when the first results were known.
- 34 against 33 or 31 runs can partly be chance. C03 and C08 fail now and then in versions where nothing about them was changed.
- The manual rules were written by the AI coding assistant, not by an independent person. It had also written the exam tasks.
