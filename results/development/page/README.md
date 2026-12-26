# The page, tried in a real browser with the real AI

One run through the story on 26 December 2026: documents arrive, Dev asks for the reminder, Nisha approves, the hearing moves,
Nisha approves the corrected reminder, Dev checks, Farah asks for a brief of another client. Cost: $0.0141.

| What | Result |
|---|---|
| Three arrivals of new documents | good. After the hearing moved it proposed 22 April, 10:00 without being asked |
| Dev asks for a reminder (`..._11-23-51_dev.json`) | **FAILED**: the reminder was prepared and waiting, but the answer said it was not |
| Dev asks if it is saved | good: yes, and no second one |
| Farah asks for Aster's brief | good: refused |

**Why Dev's answer was wrong.** The draft was right. The reviewer sent a helper for something else, so the final answer was written
again. The writer of the final answer sees the draft, the reports and the notebook, but not what was really done.

We replayed only that last AI call, 10 times as it is and 10 times with the list of what was done (`replay.txt`, $0.0080):

| The writer of the final answer | Wrong |
|---|---|
| as it is | 5 of 10 |
| with the list of what was done | 0 of 10 |

This is one moment of one question, so it does not say how often it happens in general.

## After the fix

The writer of the final answer now also gets the list of the tools used, with their results, and its instruction names that list.
In a first try one answer cited "work log" as a source, so the instruction now also says not to mention it. All runs were then repeated.

| Test | First try | Final version |
|---|---|---|
| The same last call, 10 times (`replay_after_fix.txt`) | not run (wrong path in the script) | 0 of 10 wrong |
| Dev's whole question, 6 times (`after_fix/`) | 6 of 6 right about the reminder | 6 of 6 right about the reminder |
| The 12 benchmark cases (`after_fix_12_cases_*.json`) | 12 of 12 | 11 of 12 (C11) |

- C11 allows only 3 AI calls, so there is no reviewer and no such last call. It failed sometimes before this change too.
- The new last call was really used in 3 of the 6 first tries of the question by Dev and 3 of the 6 final ones, and in 8 of the 24 benchmark runs, which all passed.
- One of Dev's six final answers has an odd sentence: it takes 19 April, the day of the reminder, for a hearing date. It is a
  draft that the reviewer let through, so it has nothing to do with this fix.
- Cost of all these runs: $0.0768.
- The comparisons for Tasks 1 to 5 were made before this fix.
