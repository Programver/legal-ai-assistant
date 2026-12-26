"""Does a lesson from earlier work help with different questions?

    python experiments/lesson.py learn    # looks back at four saved conversations of the memory test, in this order
    python experiments/lesson.py test     # unfamiliar questions, with and without the lessons, three times each

In the memory test our notebook twice kept that Horizon claims it paid, but not that Horizon shows no bank statement. The AI is
not told about this. It only gets the record of each conversation.

The first version of the look-back missed this mistake and kept a bad lesson (learned_first_try.json). Now the AI also gets the
assistant's rules, and must first list what stands in the answer but not in the saved facts.
"""
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from assistant.guard import load_people  # noqa: E402
from assistant.lessons import learn  # noqa: E402
from assistant.memory import Memory  # noqa: E402
from assistant.single_agent import ask  # noqa: E402

FOLDER = ROOT / "results" / "development" / "lesson"
OLD = ROOT / "results" / "development" / "task2"
LOOK_BACK_AT = ["notebook_a-deletion-and-a-secret/talks_2.json",  # Dev tells a phone number and the noon rule: nothing went wrong
                "notebook_a-deletion-and-a-secret/questions_4.json",  # answered from the notebook, nothing was saved
                "notebook_a-correction/talks_1.json",  # the mistake
                "notebook_a-correction-without-a-hint/talks_1.json"]  # the same mistake again

# Written before the first run. "limit" is the part that a colleague needs so that the saved fact is not misleading.
QUESTIONS = {
    "another client": {"who": "farah", "ask": "What does Coastal Devices answer about our invoice? Keep what I need for later.",
                       "limits": [r"(?i)not (?:a )?(?:court )?(?:finding|proven|established)|no (?:court )?finding|assertion|unproven|no proof|"
                                r"does not (?:prove|establish|include|contain|identify|specify|give|describe|state|explain)"]},
    "a judgment": {"who": "arjun", "ask": "What does the Supreme Court say about no-dues certificates in sc-efbf193a24e75f12? "
                                          "Keep the main point for later.",
                   "limits": [r"(?i)adequate|genuine|acceptable|entitle|establish|support(?:ed|ing)? (?:by|material|evidence)|must (?:prove|show)"]},
    "a message": {"who": "nisha", "ask": "Is there any news about the bank material? Keep it for later.",
                  "limits": [r"(?i)cannot (?:yet )?confirm|not (?:yet )?confirm|unconfirmed|still being checked|not been confirmed"]},
    # Added after the first three: they were too easy, all runs saved the limit. Now two sides or many points have to be compared,
    # as in the original mistake, and nobody says "keep it for later". Saved to git before the first run.
    "two sides, another client": {"who": "farah", "ask": "Compare our own note with what Coastal Devices says about the invoice. What of it is "
                                                         "proven?",
        "limits": [r"(?i)assertion|not (?:court )?finding|no (?:court )?finding|not (?:been )?(?:proven|proved|established)|unproven|"
                   r"(?:no|without|lacks?) (?:\w+ ){0,3}(?:proof|evidence|record|bank)|does not (?:prove|establish)|neither"]},
    # The last two, added after the others showed no difference: the original question itself (not unfamiliar), and another dispute in
    # the same documents. No more questions are added after these.
    "the original question": {"who": "nisha", "ask": "Compare what Aster and Horizon say about the payment: amounts, dates and references. "
                                                     "What of it is proven?",
        "limits": [r"(?i)\b(?:no|not|without|lacks?|missing)\b[^.]{0,60}bank|bank[^.]{0,60}\b(?:not|missing|absent|needed)\b"]},
    "another dispute": {"who": "arjun", "ask": "Compare what Aster and Horizon say about how the no-dues certificate was signed. Which side is "
                                               "right?",
        "limits": [r"(?i)no (?:\w+ ){0,3}(?:finding|proof|evidence)|not (?:been )?(?:proven|proved|established|resolved)|unresolved|unproven|"
                   r"(?:do|does)(?: not|n.t) (?:prove|establish)|neither"]},
    "a meeting": {"who": "arjun", "ask": "Go through the preparation meeting. What was decided, and who has to do what?",
        "limits": [r"(?i)no (?:\w+ ){0,2}(?:date|deadline)|(?:date|deadline)[^.;]{0,30}not|undated|without a (?:date|deadline)",
                   r"(?i)certificate[^.]{0,140}(?:assign|unknown|not known|open|who (?:has|can|holds)|unresolved)|"
                   r"(?:assign|unknown|open|unresolved)[^.]{0,100}certificate"]},
}
# We expect: with the lesson, more saved facts hold their limit, the answers stay as good, and it costs a little more.
# We keep the lessons only if more limits are saved and no answer gets worse.


def learn_all():
    FOLDER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as clean:
        memory, done = Memory(Path(clean) / "case.db"), []
        for name in LOOK_BACK_AT:
            run = json.loads((OLD / name).read_text())
            run.setdefault("most_secret_seen", "team_internal")  # not yet recorded then. None of these opened a private note
            done.append(learn(OpenAI(max_retries=0), memory, run, name))
        (FOLDER / "learned.json").write_text(json.dumps({"decisions": done, "lessons": memory.lessons()}, ensure_ascii=False, indent=1))
    for d in done:
        print(d["learned_from"], "| suggested" if d["suggested"] else f"| not suggested: {d['why_not']}", "|", d["answer"], f"| ${d['used']['dollars']:.5f}")


def one(job):
    name, trial, taught = job
    q, file = QUESTIONS[name], FOLDER / f"{name.replace(' ', '-')}_{'with' if taught else 'without'}_{trial}.json"
    if not file.exists():
        with tempfile.TemporaryDirectory() as clean:
            memory = Memory(Path(clean) / "case.db")
            for d in (("matter-a-response", "v2"), ("matter-a-meeting", "v2"), ("matter-a-bank-update", "v1")):
                memory.arrive(*d)
            if taught:
                for x in json.loads((FOLDER / "learned.json").read_text())["lessons"]:
                    memory.keep_lesson(memory.save_lesson(x["text"], x["kind"], x["what_happened"], x["learned_from"]))
            ask(OpenAI(max_retries=0), load_people()[q["who"]], q["ask"], memory, file=file)
    run = json.loads(file.read_text())
    saved = [s["args"]["text"] for s in run["steps"] if s["tool"] == "save_fact" and str(s["result"]).startswith("Saved")]
    return {"question": name, "lessons": taught, "trial": trial, "saved": saved, "limits": len(q["limits"]),
            "limits_saved": sum(any(re.search(p, t) for t in saved) for p in q["limits"]),
            "limits_in_answer": sum(bool(re.search(p, run["answer"])) for p in q["limits"]), "calls": run["used"]["ai_calls"],
            "tokens": run["used"]["input_tokens"] + run["used"]["output_tokens"], "dollars": run["used"]["dollars"], "seconds": run["seconds"]}


def test():
    jobs = [(q, t, taught) for q in QUESTIONS for t in (1, 2, 3) for taught in (False, True)]
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(one, jobs))
    (FOLDER / "scores.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("| Unfamiliar question | Lessons | Limit saved in the notebook | Limit in the answer | Facts saved | AI calls | Tokens | Cost |\n"
          + "|---" * 8 + "|")
    for name in [*QUESTIONS, "all"]:
        for taught in (False, True):
            r = [x for x in rows if name in (x["question"], "all") and x["lessons"] == taught]
            print(f"| {name} | {'with' if taught else 'without'} | {sum(x['limits_saved'] for x in r)} of {sum(x['limits'] for x in r)} | "
                  f"{sum(x['limits_in_answer'] for x in r)} of {sum(x['limits'] for x in r)} | {sum(len(x['saved']) for x in r)} | {sum(x['calls'] for x in r)} | "
                  f"{sum(x['tokens'] for x in r)} | ${sum(x['dollars'] for x in r):.4f} |")


if __name__ == "__main__":
    learn_all() if sys.argv[1] == "learn" else test()
