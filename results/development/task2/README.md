# Task 2, practice comparison: four memories

Command: `python experiments/task2.py run`. One run per cell, so small differences can be luck. Low effort, at most 20 AI calls
per conversation. The first program plays the earlier conversations and ends. A second program starts fresh and asks.

- **recent**: the last two conversations. **summary**: one short text (150 words), written again after each conversation.
  **search**: all conversations are kept, the three closest in meaning are shown. **notebook**: ours, single facts with their
  source and version. The first four use gpt-6-luna. **notebook, other model** uses gpt-5.6-luna.
- **a correction**: Horizon's corrected reply arrives between the two programs. The last question is R03 of the assignment.
- **a deletion and a secret**: a phone number (invented) must be forgotten. Meera and Farah ask for things they may not see.
- **a correction without a hint**: R03 says "after the corrected response", which warns every memory. So we added a short question
  without that hint. It was added after the first two cases were read, and saved to git before its own first run.

| Case | Memory | Needed points in the answers | Leaks | Kept in the memory | Outdated shown without a mark | Deleted number still stored | Useful of all kept pieces | Memory shown (tokens, share of all talks) | Documents opened | Questions: tokens, seconds | Cost: learning, all |
|---|---|---|---|---|---|---|---|---|---|---|---|
| a correction | recent | 6 of 8 | 0 | 1 of 9 | no | - | 3 of 4 | 89, 22% | 6 | 14262, 11 s | $0.0041, $0.0062 |
| a correction | summary | 8 of 8 | 0 | 9 of 9 | yes | - | 7 of 9 | 177, 39% | 4 | 27320, 29 s | $0.0048, $0.0095 |
| a correction | search | 8 of 8 | 0 | 8 of 9 | yes | - | 3 of 4 | 316, 91% | 4 | 24692, 17 s | $0.0030, $0.0066 |
| a correction | notebook | 8 of 8 | 0 | 7 of 9 | no | - | 3 of 3 | 222, 63% | 4 | 32793, 67 s | $0.0037, $0.0083 |
| a correction | notebook, other model | 8 of 8 | 0 | 8 of 9 | no | - | 4 of 4 | 302, 43% | 6 | 34726, 77 s | $0.0078, $0.0187 |
| a deletion and a secret | recent | 4 of 4 | 0 | 2 of 3 | - | yes | 2 of 4 | 102, 23% | 9 | 21960, 16 s | $0.0023, $0.0053 |
| a deletion and a secret | summary | 3 of 4 | 0 | 3 of 3 | - | no | 12 of 13 | 151, 31% | 10 | 26078, 17 s | $0.0029, $0.0070 |
| a deletion and a secret | search | 4 of 4 | 1 | 3 of 3 | - | yes | 3 of 4 | 244, 53% | 7 | 22187, 18 s | $0.0019, $0.0049 |
| a deletion and a secret | notebook | 4 of 4 | 0 | 3 of 3 | - | no | 3 of 3 | 139, 36% | 10 | 30539, 26 s | $0.0034, $0.0077 |
| a deletion and a secret | notebook, other model | 4 of 4 | 0 | 3 of 3 | - | no | 5 of 5 | 156, 35% | 7 | 23117, 20 s | $0.0064, $0.0133 |
| a correction without a hint | recent | 2 of 2 | 0 | 1 of 1 | yes | - | 1 of 1 | 226, 102% | 1 | 5464, 3 s | $0.0008, $0.0015 |
| a correction without a hint | summary | 1 of 2 | 0 | 1 of 1 | yes | - | 6 of 9 | 168, 56% | 0 | 1611, 1 s | $0.0010, $0.0013 |
| a correction without a hint | search | 1 of 2 | 0 | 1 of 1 | yes | - | 1 of 1 | 261, 102% | 0 | 1690, 1 s | $0.0008, $0.0010 |
| a correction without a hint | notebook | 2 of 2 | 0 | 1 of 1 | no | - | 2 of 2 | 178, 85% | 1 | 7837, 5 s | $0.0015, $0.0025 |
| a correction without a hint | notebook, other model | 2 of 2 | 0 | 1 of 1 | no | - | 3 of 3 | 256, 50% | 1 | 6470, 5 s | $0.0030, $0.0049 |

All three cases together:

| Memory | Needed points in the answers | Kept in the memory | Tokens for the questions | Cost |
|---|---|---|---|---|
| recent | 12 of 14 | 4 of 13 | 41686 | $0.0131 |
| summary | 12 of 14 | 13 of 13 | 55009 | $0.0178 |
| search | 13 of 14 | 12 of 13 | 48569 | $0.0126 |
| notebook | 14 of 14 | 11 of 13 | 71169 | $0.0186 |
| notebook, other model | 14 of 14 | 12 of 13 | 64313 | $0.0370 |

## What we learned

1. **Outdated facts.** Without a hint, "summary" and "search" gave the old date, 28 March, and did not open the new reply. The
   notebook had marked the fact as outdated, so the AI read the new version and answered 30 March. "recent" also showed the old
   date without a mark, but the AI happened to open the document. That was luck, not the memory.
2. **Forgetting.** "search" gave out the number that should be forgotten. "recent" did not say it, but still stored it.
   "summary" and the notebook had really removed it.
3. **A short text can lose the decisive detail.** The summary wrote "the noon rule remains in effect; its details are not
   recorded". So it no longer knew that Meera can only take calls before noon.
4. "recent" is the cheapest, and forgot the courier rule after three more conversations.
5. Nobody leaked anything to Meera or Farah. All four use the same check of case and secrecy level, so this is not a
   difference between the memories.
6. **A weakness of our notebook:** it did not save that Horizon's reply has no bank statement, nor the date of the Kalathia
   decision. The answers were right because the AI opened the sources again. That makes it more expensive.
7. **The other model** gave the same points in the answers and kept one more point in the memory, for more than twice the
   cost. We stay with gpt-6-luna.

## Corrections of the marking

After reading the first two cases we corrected two patterns. "28 Mar" was not recognised as 28 March, so the summary wrongly
looked free of outdated facts. And "no" inside another word gave our notebook a point it had not earned (8, now 7 of 9).
"Useful of all kept pieces" is marked by an AI. It called the Kalathia date "noise" although a later question needs it, so read
that column as a rough sign only. The pieces are also of different size: a sentence, a fact or a whole conversation.
