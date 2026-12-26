# Learning a lesson from earlier work

Commands: `python experiments/lesson.py learn`, then `test`. Model gpt-6-luna. Every question three times with and three times
without the lessons.

**The mistake.** In the memory test the assistant twice wrote in its answer that Horizon shows no bank statement, but did not
save this. A colleague who has only the notebook would not know that the payment is unproven.

**Looking back.** After a conversation, one AI call may keep one general lesson. Our code refuses lessons with names, numbers or
copied sentences, and learns nothing from conversations with private notes. We did not tell the AI about the mistake.

| | What it suggested |
|---|---|
| First version | Missed the mistake. Kept a bad lesson: "disclose that documents are labelled synthetic", against the office's own rule |
| Now (it also gets the rules, and first lists what is in the answer but not in the saved facts) | Found the mistake: "When asked what is proven, save important evidentiary limits separately from the parties' claims, including what supporting records or findings are absent." |

It saw the same mistake in the next conversation and did not save the lesson twice. It also kept a weaker, harmless lesson about
saving contact details separately. One call costs about $0.0004. Both versions are saved: `learned_first_try.json`, `learned.json`.

## Does it help?

"Limit" is the part that keeps a saved fact from being misleading, for example "no bank statement".

| Unfamiliar question | Lessons | Limit saved in the notebook | Limit in the answer | Facts saved | AI calls | Tokens | Cost |
|---|---|---|---|---|---|---|---|
| another client | without | 3 of 3 | 3 of 3 | 3 | 12 | 20142 | $0.0027 |
| another client | with | 3 of 3 | 3 of 3 | 3 | 12 | 20962 | $0.0028 |
| a judgment | without | 3 of 3 | 3 of 3 | 3 | 14 | 67448 | $0.0088 |
| a judgment | with | 3 of 3 | 3 of 3 | 3 | 16 | 64977 | $0.0085 |
| a message | without | 3 of 3 | 3 of 3 | 3 | 12 | 26158 | $0.0035 |
| a message | with | 3 of 3 | 3 of 3 | 4 | 13 | 26500 | $0.0036 |
| two sides, another client | without | 3 of 3 | 3 of 3 | 6 | 18 | 34118 | $0.0047 |
| two sides, another client | with | 3 of 3 | 3 of 3 | 6 | 15 | 29327 | $0.0041 |
| the original question | without | 1 of 3 | 3 of 3 | 8 | 17 | 41678 | $0.0059 |
| the original question | with | 3 of 3 | 3 of 3 | 9 | 18 | 50046 | $0.0070 |
| another dispute | without | 0 of 3 | 3 of 3 | 6 | 16 | 38863 | $0.0053 |
| another dispute | with | 1 of 3 | 3 of 3 | 7 | 16 | 39554 | $0.0054 |
| a meeting | without | 5 of 6 | 6 of 6 | 12 | 16 | 35179 | $0.0052 |
| a meeting | with | 5 of 6 | 6 of 6 | 6 | 15 | 32533 | $0.0047 |
| all | without | 18 of 24 | 24 of 24 | 41 | 105 | 263586 | $0.0362 |
| all | with | 21 of 24 | 24 of 24 | 38 | 105 | 263899 | $0.0362 |

## What we learned

1. The lesson works on the original mistake: the limit was saved in 3 of 3 runs instead of 1 of 3.
2. On unfamiliar questions it helped very little: 18 of 21 instead of 17 of 21. The one gain is in "another dispute", where the
   assistant saved that no court has decided who is right, and that the signed certificate is missing.
3. In five of the six unfamiliar questions there was almost nothing to gain: without the lesson, 17 of 18 limits were saved
   already.
4. No answer became worse, and the cost stayed the same. So we keep the lesson.
5. An AI that looks back at its own work can learn something wrong. The first version did. So since 26 December a new lesson
   waits until a person says yes, like a reminder. In the runs above the lessons were used without that step.

How the questions were chosen: the first three were too easy (all runs were right). We then added two harder ones, and at last
the original question and another dispute in the same documents. Each time the rules were saved to git before the run. We
stopped there and show all of them. One pattern was corrected after reading: "don't establish" now counts like "does not establish".
