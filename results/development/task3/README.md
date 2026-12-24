# Task 3, practice comparison: three ways to investigate

Questions R01 and R02 of the assignment. One run per cell, so small differences can be luck.
Command: `python experiments/task3.py run`. Model gpt-6-luna, low effort, at most 20 AI calls, the same check for all ways.

- **once**: one search, then the report. **gaps**: a draft, then a reviewer sends helpers for what is missing.
  **sides**: two lawyers argue for and against at the same time, a third one weighs both.
- The last two rows of each table change only the search, using the way "once".
- The marking rules were saved to git (commit d11085c) before the first run. We expected "sides" to find the most
  competing evidence and to cost the most, and "once" to be the cheapest and to miss the most.
- Findings and claims are marked by an AI that sees the report and the reference text, but not the labels. The same report
  can get a slightly different mark the second time. Everything else is counted by code.
- The agent never sees the reference file. After reading these results we did not change its instructions.

## Results after the fix

| Way | Question | Findings stated (+ partly) | Wrong claims accepted | Right claims not accepted | Reference judgments cited | Reference passages used | Links followed | Claims published of written | Quotes not real | AI calls | Tokens | Seconds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| once | R01 | 3 (+0) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 3 of 6 | 1 of 2 | 8 of 8 | 0 | 15 | 128318 | 37 | 0.0170 |
| once | R02 | 1 (+1) of 3 | 0 of 1 | 1 of 2 | 1 of 2 | 0 of 4 | 0 of 0 | 5 of 6 | 0 | 6 | 24396 | 24 | 0.0038 |
| gaps | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 4 of 4 | 3 of 6 | 2 of 2 | 12 of 13 | 0 | 20 | 275327 | 70 | 0.0369 |
| gaps | R02 | 3 (+0) of 3 | 0 of 1 | 0 of 2 | 2 of 2 | 1 of 4 | 0 of 0 | 7 of 11 | 0 | 17 | 133457 | 57 | 0.0187 |
| sides | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 2 of 6 | 1 of 2 | 7 of 8 | 0 | 18 | 107313 | 43 | 0.0155 |
| sides | R02 | 0 (+2) of 3 | 0 of 1 | 1 of 2 | 2 of 2 | 0 of 4 | 0 of 0 | 7 of 8 | 0 | 17 | 92214 | 42 | 0.0135 |
| once, metadata search | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 4 of 4 | 4 of 6 | 2 of 2 | 9 of 10 | 0 | 7 | 44322 | 30 | 0.0067 |
| once, metadata search | R02 | 0 (+2) of 3 | 0 of 1 | 1 of 2 | 1 of 2 | 1 of 4 | 0 of 0 | 5 of 8 | 1 | 8 | 48004 | 25 | 0.0069 |
| once, 5 long results | R01 | 3 (+0) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 3 of 6 | 1 of 2 | 10 of 10 | 0 | 20 | 213511 | 50 | 0.0279 |
| once, 5 long results | R02 | 1 (+2) of 3 | 0 of 1 | 1 of 2 | 2 of 2 | 1 of 4 | 0 of 0 | 9 of 9 | 0 | 8 | 41952 | 29 | 0.0062 |

## The fix

Some client documents write "fi" and "fl" as one joined sign. Our quote check did not know that, and rejected five correct
quotes. We repeated only the check and the marks on the same saved investigations. AI calls, tokens, seconds and cost in the
table are those of the original runs. The recheck cost about $0.014 in total and is saved in each file.

First results, before the fix:

| Way | Question | Findings stated (+ partly) | Wrong claims accepted | Right claims not accepted | Reference judgments cited | Reference passages used | Links followed | Claims published of written | Quotes not real | AI calls | Tokens | Seconds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| once | R01 | 3 (+0) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 3 of 6 | 1 of 2 | 5 of 8 | 1 | 15 | 128318 | 37 | 0.0170 |
| once | R02 | 2 (+1) of 3 | 0 of 1 | 1 of 2 | 1 of 2 | 0 of 4 | 0 of 0 | 5 of 6 | 0 | 6 | 24396 | 24 | 0.0038 |
| gaps | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 4 of 4 | 3 of 6 | 2 of 2 | 12 of 13 | 0 | 20 | 275327 | 70 | 0.0369 |
| gaps | R02 | 2 (+1) of 3 | 0 of 1 | 0 of 2 | 2 of 2 | 1 of 4 | 0 of 0 | 8 of 11 | 0 | 17 | 133457 | 57 | 0.0187 |
| sides | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 2 of 6 | 1 of 2 | 7 of 8 | 0 | 18 | 107313 | 43 | 0.0155 |
| sides | R02 | 0 (+3) of 3 | 0 of 1 | 1 of 2 | 2 of 2 | 0 of 4 | 0 of 0 | 5 of 8 | 2 | 17 | 92214 | 42 | 0.0135 |
| once, metadata search | R01 | 2 (+1) of 3 | 0 of 2 | 0 of 1 | 4 of 4 | 4 of 6 | 2 of 2 | 8 of 10 | 0 | 7 | 44322 | 30 | 0.0067 |
| once, metadata search | R02 | 0 (+2) of 3 | 0 of 1 | 1 of 2 | 1 of 2 | 1 of 4 | 0 of 0 | 5 of 8 | 1 | 8 | 48004 | 25 | 0.0069 |
| once, 5 long results | R01 | 3 (+0) of 3 | 0 of 2 | 0 of 1 | 3 of 4 | 3 of 6 | 1 of 2 | 10 of 10 | 0 | 20 | 213511 | 50 | 0.0279 |
| once, 5 long results | R02 | 1 (+2) of 3 | 0 of 1 | 1 of 2 | 2 of 2 | 1 of 4 | 0 of 0 | 6 of 9 | 2 | 8 | 41952 | 29 | 0.0062 |

## What we learned

1. No way accepted a wrong claim, and all of them noticed that the offered Gamdoor Singh passage has nothing to do with
   certificates.
2. "gaps" did best: it cited all reference judgments, accepted all right claims and stated 5 of 6 findings. It also cost the
   most: $0.056 for both questions, against $0.029 for "sides" and $0.021 for "once".
3. In both questions the reviewer noticed a judgment that was found but not opened, and sent a helper to read it.
4. We were wrong about "sides". It stated only 2 of 6 findings. We looked for the reason in the saved reports: in R02 at
   least one side wrote about economic pressure and negotiated settlements, but the referee and the final report left it out.
   In R01 neither side found the missing point. This is one run for each question, so it is an observation, not a proof.
5. "metadata" search cited more reference judgments than "plain" on R01 (4 against 3) and the same number on R02, but its
   reports stated fewer findings. No clear winner.
6. Ten short results or five long ones: the same number of findings (4 of 6). Five long ones cited one more reference
   judgment, but needed more calls and cost more ($0.034 against $0.021). We keep ten short ones.
7. The check removed claims that said more than their quote shows. It is strict: it sees only the text around one quote, so
   a claim that joins several facts can be removed although it is right.
