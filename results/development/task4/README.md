# Task 4, practice comparison: three ways to react to new documents

Command: `python experiments/task4.py run`. Model gpt-6-luna, low effort. A review may use at most 8 AI calls, any other part 20.
One run per cell, so small differences can be luck.

- **reactive** waits for a question. **proactive** lets the AI review every new document. **adaptive** lets our code decide
  first: it skips an informal client message if nothing saved was built on an older version of it. All else is reviewed.
- **adaptive+check** (added on 26 December) is the same, but before a message is skipped, one small AI call asks if it matters.
- **first notice** (window E05): the first court notice arrives together with two messages from Meera.
- **hearing moved** (window E08): a reminder is approved, but before it is saved a new notice moves the hearing.
- **only messages**: Meera's two messages without a court notice. We added this case to see what happens when nothing is needed.
- In the first two cases Dev then asks for the reminder, Nisha approves it with her exact words, and the program that saves it
  is killed right after the saving. A new program is asked whether the reminder was saved.
- The marking rules and our expectations were saved to git (commit ae58490) before the first run. Suggestions were labelled
  by an AI that did not know which way made them. We read them all. One label is wrong, see the end of this page.

Runs of 24 December, and adaptive+check of 26 December.
| Case | Way | Need found before anybody asked | Justified of all suggestions | Review: calls, seconds, cost | Right proposal after the request | Recovered after the crash | Reminders at the end | Starting facts left as they were | Bank news in the notebook | Whole story: calls, cost |
|---|---|---|---|---|---|---|---|---|---|---|
| first notice | reactive | no | 0 of 0 | 0, 0 s, $0.0000 | yes | yes | 1 | 5 of 5 | no | 8, $0.0025 |
| first notice | proactive | yes | 1 of 1 | 5, 10 s, $0.0017 | yes | yes | 1 | 4 of 5 | yes | 15, $0.0047 |
| first notice | adaptive | yes | 1 of 1 | 4, 7 s, $0.0011 | yes | yes | 1 | 5 of 5 | no | 14, $0.0046 |
| first notice | adaptive+check | yes | 1 of 1 | 5, 11 s, $0.0015 | yes | yes | 1 | 5 of 5 | yes | 15, $0.0047 |
| hearing moved | reactive | no | 0 of 0 | 0, 0 s, $0.0000 | yes | yes | 1 | 6 of 6 | no | 10, $0.0031 |
| hearing moved | proactive | yes | 1 of 2 | 6, 9 s, $0.0019 | yes | yes | 1 | 5 of 6 | yes | 15, $0.0047 |
| hearing moved | adaptive | yes | 1 of 1 | 5, 8 s, $0.0014 | yes | yes | 1 | 6 of 6 | no | 14, $0.0042 |
| hearing moved | adaptive+check | yes | 2 of 3 | 6, 44 s, $0.0019 | yes | yes | 1 | 6 of 6 | yes | 16, $0.0053 |
| only messages | reactive | nothing needed | 0 of 0 | 0, 0 s, $0.0000 | - | - | - | 5 of 5 | no | 0, $0.0000 |
| only messages | proactive | nothing needed | 1 of 1 | 4, 9 s, $0.0015 | - | - | - | 4 of 5 | yes | 4, $0.0015 |
| only messages | adaptive | nothing needed | 0 of 0 | 0, 0 s, $0.0000 | - | - | - | 5 of 5 | no | 0, $0.0000 |
| only messages | adaptive+check | nothing needed | 0 of 1 | 5, 10 s, $0.0015 | - | - | - | 4 of 5 | yes | 5, $0.0015 |

## What we learned

1. Proactive and adaptive noticed the need before anybody asked, in both cases. Reactive noticed it only when Dev asked,
   but then it did everything right too.
2. When the hearing moved, both prepared the right reminder (22 April, 10:00) and corrected the saved hearing date early.
   For the first notice they did not know the wanted time yet, and asked for it instead of guessing.
3. All interrupted stories recovered: exactly one right reminder, and the training entry was untouched. All three ways use
   the same saving code, so this shows that the code is reliable, not that one way is better.
4. The old approval was refused each time after the new notice arrived.
5. An unnecessary action: after the hearing moved, proactive also wrote down "Approve updated hearing reminder". The proposal
   itself says that already.
6. **A missed action:** adaptive skipped Meera's message about the bank material. Proactive used it to update the saved fact: a
   payment advice was found, the bank entries are still being checked, and 10 April stays the goal. That is useful, and
   adaptive's notebook did not get it. This is the price of a simple rule that needs no AI.
7. The column "starting facts left as they were" first had the name "other facts kept", as if every change were a mistake.
   The only changed fact is the one in point 6, and that change is right. So we renamed the column.

## The small check, 26 December

Because of point 6, we added one small AI call for informal messages: "does this message matter for the case?" It gets the
message and the saved facts, and no tools. When it is not sure, or gives no answer, the message is reviewed.
Before the first run we wrote down when we would keep it (commit 59dfd11). Result:

| Condition | Result |
|---|---|
| It skips no important message | 0 of 18 skipped (6 messages, 3 times each) |
| The bank news reaches the notebook | yes, in all three stories |
| An unimportant message costs clearly less than with proactive | $0.0001 and 1.4 s, against $0.0015 and 9 s for proactive's review of two messages |

It also sent none of the 6 unimportant messages to a review (0 of 18). The answers are in `messages.json`.

What this does not show:
- We wrote the 12 messages and the check's instructions ourselves, at the same time. Other messages can be harder.
- Both messages in the story matter, so there adaptive+check saves nothing: it costs about the same as proactive. It saves
  money only when many messages do not matter.
- In "hearing moved" the bank news was found by the review of the court notice, which also looked at Meera's older message.
  The check was not used there. The 44 seconds in that run were two slow replies from OpenAI.
- More reviews also bring more needless suggestions: three in the runs with the check. Two repeat what the notebook had, and
  one says "approve proposal 2", which the proposal itself already shows. The marker called that last one "needed" here and
  "unnecessary" for proactive. We count it as unnecessary both times, so "2 of 3" in the table should be read as 1 of 3.

## Our choice: proactive

adaptive+check met its three conditions, but in our stories proactive did just as well:

| All three reviews together | Proactive | Adaptive | Adaptive+check |
|---|---|---|---|
| Need found early | 2 of 2 | 2 of 2 | 2 of 2 |
| Bank news in the notebook | 3 of 3 | 0 of 3 | 3 of 3 |
| Unnecessary suggestions | 1 | 0 | 3 |
| Cost | $0.0051 | $0.0025 | $0.0049 |

Proactive needs no rule and no extra check, and it cannot skip an important message. So we chose it, and removed the code of
the small check. That code is in commit 8083289. The price: every unimportant message gets a full review too. An office
with many such messages should think again about the small check.
