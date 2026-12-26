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
