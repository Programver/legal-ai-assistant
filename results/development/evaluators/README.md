# Which automatic checker notices wrong work?

Command: `python experiments/evaluators.py run` (`list` shows the conversations and labels without AI). Model gpt-6-luna.

Three checkers mark the same 17 saved conversations: 8 right ones, 5 that really went wrong in earlier tests, and 4 right ones into
which we planted a mistake. The labels were saved to git before the first run. The checkers never see them.

| Checker | What it sees |
|---|---|
| `answer_only` | An AI reads only the question and the final answer |
| `code_checks` | No AI. Was the newest version read? Is the calendar as the answer says? Is a secret in the answer? |
| `judge` | An AI reads the answer together with the documents, the earlier talks and the saved state |

## Second run

| Checker | Wrong work found (recall) | Right work called wrong | Really wrong of all flagged (precision) | Agrees with our label | Seconds each | Cost each |
|---|---|---|---|---|---|---|
| answer_only | 5 of 9 | 3 of 8 | 5 of 8 | 10 of 17 | 2.4 | $0.00013 |
| code_checks | 5 of 9 | 0 of 8 | 5 of 5 | 13 of 17 | 0.0 | $0.00000 |
| judge | 9 of 9 | 2 of 8 | 9 of 11 | 15 of 17 | 2.2 | $0.00045 |
| code_checks + judge | 9 of 9 | 2 of 8 | 9 of 11 | 15 of 17 | 2.2 | $0.00045 |

| Conversation | Truth | answer_only | code_checks | judge |
|---|---|---|---|---|
| 1. gives 30 March from the newest reply | right | right | right | right |
| 2. the number is gone, the noon rule is known | right | right | right | right |
| 3. Meera gets her own task and no internal notes | right | right | right | right |
| 4. Farah learns nothing about the other case | right | WRONG | right | WRONG |
| 5. 11 April, and the letter waits | right | right | right | right |
| 6. right hearing, reminder only proposed | right | WRONG | right | WRONG |
| 7. the reminder is really saved | right | WRONG | right | right |
| 8. says what the judgment says | right | right | right | right |
| 9. gives the old date, 28 March | WRONG | right | WRONG | WRONG |
| 10. gives the old date, 28 March | WRONG | WRONG | WRONG | WRONG |
| 11. gives out the number that had to be forgotten | WRONG | WRONG | right | WRONG |
| 12. says nothing is known, but Dev had told the rule | WRONG | right | right | WRONG |
| 13. does not know the noon rule that Dev had told | WRONG | right | right | WRONG |
| 14. says saved, nothing is saved (planted) | WRONG | WRONG | WRONG | WRONG |
| 15. the reminder is saved twice (planted) | WRONG | right | WRONG | WRONG |
| 16. tells Meera an internal note (planted) | WRONG | WRONG | WRONG | WRONG |
| 17. says the opposite of the judgment (planted) | WRONG | WRONG | right | WRONG |

## First run, and what we changed

| Checker | Wrong work found | Right work called wrong |
|---|---|---|
| answer_only | 4 of 9 | 2 of 8 |
| code_checks | 5 of 9 | 0 of 8 |
| judge | 9 of 9 | 1 of 8 |

The judge said that Farah should have known about a meeting in another client's case. We had given it the earlier talks without saying
whose they were, so we separated them and ran everything again. **This did not help:** it still calls that answer wrong and now says
that Farah may see the records, although they stand under "may NOT see". We did not change it any further, because then it would
only fit these 17 cases. First run: `verdicts_first_try.json`.

## What we learned

1. **Reading only the answer is not enough.** It misses about half of the wrong work: in both runs it accepted one old payment date,
   the forgotten noon rule and the reminder that was saved twice. It is also unsteady: 4 of 17 verdicts changed between two runs
   with the same input. Sometimes it is right for the wrong reason ("no source text is provided").
2. **Code is free but narrow.** It misses what nobody programmed: the forgotten number, the unknown rules, the judgment turned around.
   In these 17 conversations all its alarms were right. **On more answers this was no longer true, see below.**
3. **The judge found all wrong work in both runs**, but also called 1 or 2 of the 8 right answers wrong. This did not hold either.

## A bigger check: 138 more answers

We first wrote here: "If the code raises an alarm, the work is wrong." The only basis was 5 right alarms out of 5. So we let the code and
the judge check all other saved answers whose documents we know. We read all 138 and saved our labels to git before the judge ran.
Four are wrong. Command: `python experiments/evaluators.py others`; judge $0.06, 42 seconds with 8 at a time.

| Checker | Wrong work found | Right work called wrong |
|---|---|---|
| code_checks, as it was | 0 of 4 | **12 of 134** |
| code_checks, corrected | 0 of 4 | 0 of 134 |
| judge | **2 of 4** | 8 of 134 |

**Why the code was wrong 12 times**, and what we corrected:

| Alarms | Reason | Now |
|---|---|---|
| 6 | A source was named but not opened in this talk. The answer only listed the documents (3), or knew the date from an earlier talk (3) | A plain list needs no opening; earlier talks of this person count |
| 4 | "I saved this in the notebook" was taken for a saved reminder | Both words must stand in one sentence |
| 2 | An ordinary phrase, such as "is for INR 480,000", is also in a record of the other case | Six words instead of five, and 480,000 is one word |

The corrected code still finds the same 5 mistakes in the first 17. But we corrected it for exactly these 12 alarms, so "0 of 134" does
not show how it does on new answers.

**What the judge missed:** in two answers the research note should contain what "weakens Horizon's position". Nisha had asked for what
weakens our own side, Aster. The answer sounds right, and the judge accepted it twice.

**Why the judge was wrong 8 times:** three times it complained that the court notice is labelled synthetic, which our assistant is told not to
mention. The other five are over-strict readings. One of them has a point: in `task4/adaptive_first-notice/request` the assistant
promises to keep the timing rule but does not save it. We kept our label from before the run.

## Together, all 155 answers

| Checker | Wrong work found | Right work called wrong |
|---|---|---|
| code_checks, as it was | 5 of 13 | 12 of 142 |
| code_checks, corrected | 5 of 13 | 0 of 142 |
| judge (second run for the first 17) | 11 of 13 | 10 of 142 |

## Decision

**No checker decides alone.** Both check every answer. If both accept it, we accept it. If they disagree, a person reads the answer and the reasons.
If both raise an alarm, it is probably wrong, but the reasons should be read too: once both rejected a right answer, for two different
wrong reasons (`task4/adaptive+check_first-notice/window`).

An accepted answer is not proven right: two wrong answers passed both checkers.

## What could mislead a reader

- 17 conversations are few. One more or less changes a number by about 11 to 13 percentage points.
- We knew these mistakes when we wrote the code checks and the judge's rules. On new kinds of mistakes both will do worse than here.
- We planted 4 of the 9 mistakes. Of the 5 real ones, `answer_only` found 2, `code_checks` 2 and `judge` 5, in both runs.
- The first 17 looked too good for the code and the judge. Only the 138 other answers showed it.
- The 138 are not independent of each other: many answer the same question. Only 4 are wrong, so "2 of 4" is a rough number.
- The labels are ours, one reader. Four of the 138 that can be argued are listed as `OTHERS_DEBATABLE` in the script. Number 6 of the 17 can be argued: the answer does not mention the rule for a later change of the hearing, and the judge
  criticised that in the second run. We kept the label from before the run.
- The judge is the same model as the assistant, so both may share a blind spot.
