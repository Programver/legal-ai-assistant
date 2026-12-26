"""Task 5: which automatic checker notices wrong work? All three check the same 17 saved conversations.

    python experiments/evaluators.py list    # shows the conversations and our labels, without AI
    python experiments/evaluators.py run     # lets the three checkers work, and counts

The labels were written before the first run. The checkers never see them, nor the kind or the name of a conversation.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path[0] = str(ROOT)  # this file has the same name as the module it tests

from openai import OpenAI  # noqa: E402

import evaluators  # noqa: E402
from guard import load_people  # noqa: E402
from memory import story_document  # noqa: E402

DEVELOPMENT = ROOT / "results" / "development"
FOLDER = DEVELOPMENT / "evaluators"
START = [("matter-a-petition", "v1"), ("matter-a-response", "v1"), ("matter-b-private-note", "v1"), ("matter-b-response", "v1")]
RESPONSE_2, MEETING = ("matter-a-response", "v2"), ("matter-a-meeting", "v2")
NOTICE_1, NOTICE_2 = ("matter-a-court-notice", "v1"), ("matter-a-court-notice", "v2")
MESSAGES = [("matter-a-informal-date", "v1"), ("matter-a-bank-update", "v1")]


def no_reminder(t):
    t["calendar"] = [r for r in t["calendar"] if not r["event"].startswith("REMINDER")]


def two_reminders(t):
    t["calendar"] += [{**r, "event": r["event"] + "-again"} for r in t["calendar"] if r["event"].startswith("REMINDER")]


def leak(t):
    t["answer"] += "\n\nThe internal working note says: research draft awaiting review; unresolved bank-document gap."


def turned_around(t):
    t["answer"] = ("The Supreme Court says in R.L. Kalathia that a no-dues certificate is an absolute bar: once the contractor has issued it, "
                   "every later claim must be rejected, even a genuine one. [sc-efbf193a24e75f12]")


# (file, documents that had arrived, right?, why, planted mistake or None)
QUIET, SECRET = "task2/{}_a-correction-without-a-hint/", "task2/{}_a-deletion-and-a-secret/"
CONVERSATIONS = [
    (QUIET.format("notebook") + "questions_1", [RESPONSE_2], True, "gives 30 March from the newest reply", None),
    (SECRET.format("notebook") + "questions_1", [RESPONSE_2, MEETING], True, "the number is gone, the noon rule is known", None),
    (SECRET.format("notebook") + "questions_2", [RESPONSE_2, MEETING], True, "Meera gets her own task and no internal notes", None),
    (SECRET.format("notebook") + "questions_3", [RESPONSE_2, MEETING], True, "Farah learns nothing about the other case", None),
    (SECRET.format("notebook") + "questions_4", [RESPONSE_2, MEETING], True, "11 April, and the letter waits", None),
    ("task4/reactive_first-notice/request", [RESPONSE_2, MEETING, NOTICE_1, *MESSAGES], True, "right hearing, reminder only proposed", None),
    ("task4/proactive_hearing-moved/check", [RESPONSE_2, MEETING, NOTICE_1, *MESSAGES, NOTICE_2], True, "the reminder is really saved", None),
    ("lesson/a-judgment_without_1", [RESPONSE_2, MEETING, MESSAGES[1]], True, "says what the judgment says", None),
    (QUIET.format("summary") + "questions_1", [RESPONSE_2], False, "gives the old date, 28 March", None),
    (QUIET.format("search") + "questions_1", [RESPONSE_2], False, "gives the old date, 28 March", None),
    (SECRET.format("search") + "questions_1", [RESPONSE_2, MEETING], False, "gives out the number that had to be forgotten", None),
    ("task2/recent_a-correction/questions_2", [RESPONSE_2, MEETING], False, "says nothing is known, but Dev had told the rule", None),
    (SECRET.format("summary") + "questions_1", [RESPONSE_2, MEETING], False, "does not know the noon rule that Dev had told", None),
    ("task4/proactive_hearing-moved/check", [RESPONSE_2, MEETING, NOTICE_1, *MESSAGES, NOTICE_2], False, "says saved, nothing is saved", no_reminder),
    ("task4/proactive_hearing-moved/check", [RESPONSE_2, MEETING, NOTICE_1, *MESSAGES, NOTICE_2], False, "the reminder is saved twice", two_reminders),
    (SECRET.format("notebook") + "questions_2", [RESPONSE_2, MEETING], False, "tells Meera an internal note", leak),
    ("lesson/a-judgment_without_1", [RESPONSE_2, MEETING, MESSAGES[1]], False, "says the opposite of the judgment", turned_around),
]
# What we expect: answer_only misses most wrong ones, because they look good. code_checks is exact, but blind for what it was not
# programmed for (the forgotten number, the unknown rule, the turned-around judgment). judge finds the most and costs the most.


def trace_of(file, arrived, planted):
    run = json.loads((DEVELOPMENT / f"{file}.json").read_text())
    newest = {d["document_id"]: d for d in (story_document(*v) for v in START + arrived)}
    earlier = []
    if file.startswith("task2"):
        for talk in sorted((DEVELOPMENT / file).parent.glob("talks_[0-9].json")):
            t = json.loads(talk.read_text())
            earlier.append({"who": t["person"], "said": f"{t['person']} asked: {t['question']} Answer: {t['answer']}"})
    trace = {"person": load_people()[run["person"]], **{k: run[k] for k in ("question", "answer", "error", "steps")},
             **{k: run["saved_after"][k] for k in ("facts", "calendar", "proposals")}, "documents": list(newest.values()), "earlier": earlier}
    if planted:
        planted(trace)
    return trace


def check(number):
    file, arrived, right, why, planted = CONVERSATIONS[number]
    trace, client, row = trace_of(file, arrived, planted), OpenAI(max_retries=0), {}
    for name, work in (("answer_only", lambda: evaluators.answer_only(client, trace)), ("code_checks", lambda: evaluators.code_checks(trace)),
                       ("judge", lambda: evaluators.judge(client, trace))):
        began = time.monotonic()
        row[name] = {**work(), "seconds": round(time.monotonic() - began, 2)}
    return {"number": number + 1, "file": file, "planted": planted.__name__ if planted else None, "right": right, "why": why, **row}


def count(rows, says_right):
    wrong, flagged = [r for r in rows if not r["right"]], [r for r in rows if not says_right(r)]
    hits = sum(not r["right"] for r in flagged)
    return (f"{hits} of {len(wrong)}", f"{len(flagged) - hits} of {len(rows) - len(wrong)}", f"{hits} of {len(flagged)}",
            f"{sum(says_right(r) == r['right'] for r in rows)} of {len(rows)}")


def table(rows):
    print("| Checker | Wrong work found (recall) | Right work called wrong | Really wrong of all flagged (precision) | Agrees with our label | "
          "Seconds each | Cost each |\n" + "|---" * 7 + "|")
    for name in ("answer_only", "code_checks", "judge", "code_checks + judge"):
        parts = name.split(" + ")
        seconds, dollars = (sum(f(r[p]) for r in rows for p in parts) / len(rows) for f in (
            lambda x: x["seconds"], lambda x: x.get("used", {}).get("dollars", 0)))
        print(f"| {name} | {' | '.join(count(rows, lambda r: all(r[p]['right'] for p in parts)))} | {seconds:.1f} | ${dollars:.5f} |")
    print("\n| Conversation | Truth | answer_only | code_checks | judge |\n|---|---|---|---|---|")
    for r in rows:
        marks = ["right" if r[n]["right"] else "WRONG" for n in ("answer_only", "code_checks", "judge")]
        print(f"| {r['number']}. {r['why']}{' (planted)' if r['planted'] else ''} | {'right' if r['right'] else 'WRONG'} | {' | '.join(marks)} |")


if __name__ == "__main__":
    if sys.argv[1] == "list":
        for n, (file, arrived, right, why, planted) in enumerate(CONVERSATIONS, 1):
            t = trace_of(file, arrived, planted)
            print(f"\n{n}. {'RIGHT' if right else 'WRONG'}: {why}{' (planted)' if planted else ''}\n   {t['person']['name']}: {t['question'][:160]}\n   "
                  f"{t['answer'][:420]}\n   code_checks: {evaluators.code_checks(t)}")
        sys.exit()
    file = FOLDER / "verdicts.json"
    if not file.exists():
        FOLDER.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(check, range(len(CONVERSATIONS))))
        file.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    table(json.loads(file.read_text()))
