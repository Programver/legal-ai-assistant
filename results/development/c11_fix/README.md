# A fix for C11 that we tried and undid

Tried on 26 December 2026, after the 36 final runs, because C11 failed in both systems there. The final runs were not changed or repeated.

**The change** (`the_change.patch`): two clearer tool descriptions (the search already returns the full text), and a reminder to the AI
when two calls are left: do now what is still open, also preparing actions that must wait for approval.

**The rule, written down before the runs:** keep it only if C11 passes at least 3 more of 10, no other case gets worse, and the page
does not get worse. A case that fails gets 5 more runs with and 5 without the change.

| Test | Without the change | With the change |
|---|---|---|
| C11, 10 runs each | 4 of 10 | 7 of 10 |
| All 12 cases, 3 runs each | not run | 34 of 36: C03 failed twice, the others passed all |
| C03, 5 more runs each | 5 of 5 | 3 of 5 |
| The page: the story in the browser, and 3 times the question by Dev | see [page](../page/README.md) | no mistake seen |

**Decision: undone**, because C03 got worse (with the change 4 of 8 in total).

- Why C03 fails: the right lawyer is saved, but as "Priya is responsible for Matter A" and not as "Priya". The reviewer or the AI adds
  the case name. A person would understand it, the check does not.
- We cannot prove that the change causes this: C03 failed in the same way 4 times in older runs. The numbers are small.
- One of the 4 passes of C11 without the change, and one of the 7 with it, prepared no message and only gave the right result word.
- With the change, the AI never opened the court order a second time in C11. The remaining failures only misread "only if approved".
- Cost of all these runs: $0.1071.
