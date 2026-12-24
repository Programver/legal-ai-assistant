# Search test (no OpenAI used)

How many of the right judgments does each search method put near the top?
Command: `python experiments/search.py pool`, then `score`. It now covers only the two supplied versions. Keyword search
and the re-rankers did not help, so their code was removed. The full code behind this table is in git commit a1d5b5b, and
the raw results of all methods are in `orders_all_methods.json`.
Computer: 4 CPU cores, no graphics card.

- 12 topics, each asked once in everyday words and once in legal words: 24 searches.
- 46 right judgments for 12 topics, among 230. So "both" counts to 92.
- Order in git: the questions and methods first, then the answer key, then the scores. Only the big re-ranker was added
  after seeing the first scores, because the small one may simply have been too weak.
- The answer key was made with AI help, from short summaries in a mixed list that did not say which method found what.
  It is not checked by a lawyer. A right judgment that no method had in its top 5, and that rarely uses the topic's words,
  could be missing from it.

| Method | Everyday words, top 5 | Legal words, top 5 | Both, top 5 | Both, top 10 | Both, top 50 | Seconds per search |
|---|---|---|---|---|---|---|
| meaning, plain (now) | 30 of 46 | 38 of 46 | 68 of 92 | 79 of 92 | 90 of 92 | 0.58 |
| meaning, metadata | 30 of 46 | 38 of 46 | 68 of 92 | 83 of 92 | 92 of 92 | 0.20 |
| words | 23 of 46 | 37 of 46 | 60 of 92 | 74 of 92 | 89 of 92 | 0.02 |
| meaning + words | 29 of 46 | 40 of 46 | 69 of 92 | 80 of 92 | 90 of 92 | 0.20 |
| meaning, 50 re-ranked | 25 of 46 | 36 of 46 | 61 of 92 | 78 of 92 | 90 of 92 | 1.73 |
| meaning + words, 50 re-ranked | 25 of 46 | 36 of 46 | 61 of 92 | 78 of 92 | 90 of 92 | 1.65 |
| meaning, 20 re-ranked by a big model | 29 of 46 | 38 of 46 | 67 of 92 | 80 of 92 | 87 of 92 | 12.73 |

## What we learned

1. Showing 10 judgments instead of 5 helps most: 79 of 92 instead of 68.
2. Legal words work better than everyday words: 38 of 46 against 30, in the top 5.
3. The two supplied versions are equal in the top 5. "metadata" is a little better in the top 10 (83 against 79).
   The difference is small, so both stay open for the comparison with the whole assistant.
4. Neither re-ranker helped: 61 and 67 against 68. The big one also needs 13 seconds for one search.

Decision: the assistant now sees 10 judgments with 1,000 characters each, instead of 5 with 2,000. That is about the same
amount of text. Not tested yet: whether the shorter passages make the final answers better or worse.

Found on the way: the back wages question of Task 1 has six right judgments, but our checklist names only three.
The old scores stay as they are. The list must be corrected before the final runs.
