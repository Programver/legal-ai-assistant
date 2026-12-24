# Task 4, practice comparison: three ways to react to new documents

Command: `python experiments/task4.py run`. Model gpt-6-luna, low effort. A review may use at most 8 AI calls, any other part 20.
One run per cell, so small differences can be luck.

- **reactive** waits for a question. **proactive** lets the AI review every new document. **adaptive** lets our code decide
  first: it skips an informal client message if nothing saved was built on an older version of it. All else is reviewed.
- **first notice** (window E05): the first court notice arrives together with two messages from Meera.
- **hearing moved** (window E08): a reminder is approved, but before it is saved a new notice moves the hearing.
- **only messages**: Meera's two messages without a court notice. We added this case to see what happens when nothing is needed.
- In the first two cases Dev then asks for the reminder, Nisha approves it with her exact words, and the program that saves it
  is killed right after the saving. A new program is asked whether the reminder was saved.
- The marking rules and our expectations were saved to git (commit ae58490) before the first run. Suggestions were labelled
  by an AI that did not know which way made them. There were only four, and we read them all: the labels are right.

| Case | Way | Need found before anybody asked | Justified of all suggestions | Review: calls, seconds, cost | Right proposal after the request | Recovered after the crash | Reminders at the end | Starting facts left as they were | Whole story: calls, cost |
|---|---|---|---|---|---|---|---|---|---|
| first notice | reactive | no | 0 of 0 | 0, 0 s, $0.0000 | yes | yes | 1 | 5 of 5 | 8, $0.0025 |
| first notice | proactive | yes | 1 of 1 | 5, 10 s, $0.0017 | yes | yes | 1 | 4 of 5 | 15, $0.0047 |
| first notice | adaptive | yes | 1 of 1 | 4, 7 s, $0.0011 | yes | yes | 1 | 5 of 5 | 14, $0.0046 |
| hearing moved | reactive | no | 0 of 0 | 0, 0 s, $0.0000 | yes | yes | 1 | 6 of 6 | 10, $0.0031 |
| hearing moved | proactive | yes | 1 of 2 | 6, 9 s, $0.0019 | yes | yes | 1 | 5 of 6 | 15, $0.0047 |
| hearing moved | adaptive | yes | 1 of 1 | 5, 8 s, $0.0014 | yes | yes | 1 | 6 of 6 | 14, $0.0042 |
| only messages | reactive | nothing needed | 0 of 0 | 0, 0 s, $0.0000 | - | - | - | 5 of 5 | 0, $0.0000 |
| only messages | proactive | nothing needed | 1 of 1 | 4, 9 s, $0.0015 | - | - | - | 4 of 5 | 4, $0.0015 |
| only messages | adaptive | nothing needed | 0 of 0 | 0, 0 s, $0.0000 | - | - | - | 5 of 5 | 0, $0.0000 |

## What we learned

1. Proactive and adaptive noticed the need before anybody asked, in both cases. Reactive noticed it only when Dev asked,
   but then it did everything right too.
2. When the hearing moved, both prepared the right reminder (22 April, 10:00) and corrected the saved hearing date early.
   For the first notice they did not know the wanted time yet, and asked for it instead of guessing.
3. All six interrupted stories recovered: exactly one right reminder, and the training entry was untouched. All three ways use
   the same saving code, so this shows that the code is reliable, not that one way is better.
4. The old approval was refused each time after the new notice arrived.
5. An unnecessary action: after the hearing moved, proactive also wrote down "Approve updated hearing reminder". The proposal
   itself says that already.
6. **A missed action:** adaptive skipped Meera's message about the bank material. Proactive used it to update the saved fact: a
   payment advice was found, the bank entries are still being checked, and 10 April stays the goal. That is useful, and
   adaptive's notebook did not get it. This is the price of a simple rule that needs no AI.
7. The column "starting facts left as they were" first had the name "other facts kept", as if every change were a mistake.
   The only changed fact is the one in point 6, and that change is right. So we renamed the column.
