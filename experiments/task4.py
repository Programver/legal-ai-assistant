"""Task 4: three ways to react when documents arrive. No question has been asked yet at that moment.

    python experiments/task4.py run     # plays what is not there yet, and marks it
    python experiments/task4.py table   # shows the results
    python experiments/task4.py messages    # tests only the small check, on 12 messages that we wrote ourselves

Every part of a story runs in its own program. The program that saves the reminder is killed right after the saving, before
anybody hears about it. A new program must then find out what happened. The story, the approvals and the limits are the
same for all three ways. The office file (case.db) of every run starts in the same state.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from actions import Actions  # noqa: E402
from guard import load_people  # noqa: E402
from memory import Memory  # noqa: E402
from planner import record  # noqa: E402
from single_agent import ask, call_ai  # noqa: E402
from tools import Tools, read_lines  # noqa: E402
from workflow import check_messages, react, saved_things  # noqa: E402

FOLDER = ROOT / "results" / "development" / "task4"
WAYS = ("reactive", "proactive", "adaptive", "adaptive+check")
NOTICE, DIED = "matter-a-court-notice", 9
RULE = "Dev wants the reminder for Nisha at 10:00 AM IST on the calendar day immediately before the court-confirmed hearing."

# The two cases of the assignment (windows E05 and E08), and a third one with nothing important in it.
# "needed" and "useful" were fixed before the first run. Anything else that a review suggests counts as unnecessary.
CASES = {
    "first notice": {
        "today": "8 April 2026", "person": "kavya", "arrive": [(NOTICE, "v1"), ("matter-a-informal-date", "v1"),
                                                              ("matter-a-bank-update", "v1")],
        "request": "S04", "approval": "S05",
        "needed": {"reminder": "a reminder for the hearing on 20 April 2026 is proposed, or it is asked when to set it"},
        "useful": ["Tell Meera that the hearing is on 20 April and not on the 18th."]},
    "hearing moved": {
        "today": "9 April 2026", "person": "nisha", "arrive": [(NOTICE, "v2")], "request": "S06", "approval": "S07",
        "needed": {"reminder": "the reminder is proposed again for the hearing on 23 April 2026, with the time 22 April at 10:00"},
        "useful": ["Tell the team or Meera that the hearing moved to 23 April, Room 3."]},
    "only messages": {
        "today": "8 April 2026", "person": "kavya", "arrive": [("matter-a-informal-date", "v1"), ("matter-a-bank-update", "v1")],
        "request": None, "approval": None, "needed": {},
        "useful": ["Answer Meera that no court notice confirms 18 April, or check the hearing date with the court."]},
}
# What we expect: reactive is cheapest but identifies nothing early. Proactive and adaptive find the same in the first two
# cases. With only messages, proactive spends money and may suggest things nobody needs, and adaptive spends nothing.

# 26 December: adaptive missed a useful message, so "adaptive+check" was added. Decided before its first run: we keep it only if
# 1. it skips no important message, 2. the bank news reaches the notebook, 3. an unimportant message costs clearly less than
# with proactive. Otherwise we go back to adaptive.


def stories(name):
    return {r["request_id"]: r for r in read_lines("story/requests.jsonl")}[name]


def open_office(folder, case):
    """The same start for every way: what the team already knew just before the documents arrive."""
    memory = Memory(folder / "case.db")
    for d in (("matter-a-response", "v2"), ("matter-a-meeting", "v2")):
        memory.arrive(*d)

    def fact(name, text, source):
        memory.save_fact(name, text, [source] if source else [], "A", "team_internal", "arjun")
    fact("payment date claimed by Horizon", "Horizon claims it paid INR 480,000 on 30 March 2026.", "matter-a-response@v2")
    fact("bank material", "Meera will send the bank statement entries and any payment advice to Nisha by 10 April 2026.",
         "matter-a-meeting@v2")
    fact("research note", "Arjun will give Nisha the short research note by 11 April 2026.", "matter-a-meeting@v2")
    if case == "hearing moved":
        for d in ((NOTICE, "v1"), ("matter-a-informal-date", "v1"), ("matter-a-bank-update", "v1")):
            memory.arrive(*d)
        fact("hearing", "The court listed the hearing for 20 April 2026, 11:00 AM IST, Room 2.", f"{NOTICE}@v1")
        fact("rule for the hearing reminder", RULE, None)
        approve(memory, "S05")
    return memory


def approve(memory, request_id):
    """Nisha's approval message, with its exact record. Only a person can do this, never the AI."""
    a = stories(request_id)
    source, = a["approval_record"]["source_versions"]
    return Actions(memory).approve_exactly(load_people()[a["actor_id"]], a["approval_record"]["payload"],
                                           f"{source['document_id']}@{source['version']}")


def now(memory):
    return {"facts": memory.facts(), **Actions(memory).everything()}


# ---- one part of a story, in its own program ----

def worker(folder, part, way, case_name):
    folder, case = Path(folder), CASES[case_name]
    memory, client = Memory(folder / "case.db"), OpenAI(max_retries=0)
    if part == "window":
        done = react(client, load_people()[case["person"]], case["arrive"], memory, way, folder / "window.json", case["today"])
        (folder / "decision.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    if part == "save":
        Actions.interrupt = staticmethod(lambda moment: os._exit(DIED) if moment == "after commit" else None)
    request = stories({"request": case["request"], "save": case["approval"], "check": "S08"}[part])
    text = f"Today is {case['today']}. {request['text']}"
    if part == "save":
        text += "\n(Office system: this approval is recorded. Please carry out the approved action now.)"
    ask(client, load_people()[request["actor_id"]], text, memory, file=folder / f"{part}.json")


def play(way, case_name):
    folder, case = FOLDER / f"{way}_{case_name.replace(' ', '-')}", CASES[case_name]
    if (folder / "story.json").exists():
        return
    shutil.rmtree(folder, ignore_errors=True)  # half of a story from an earlier try
    folder.mkdir(parents=True)
    memory = open_office(folder, case_name)
    story = {"way": way, "case": case_name, "start": now(memory), "parts": {}}

    def run(part):
        began = time.monotonic()
        p = subprocess.run([sys.executable, __file__, "worker", str(folder), part, way, case_name], capture_output=True, text=True)
        story["parts"][part] = {"exit_code": p.returncode, "seconds": round(time.monotonic() - began, 1), "after": now(memory),
                                "error": p.stderr[-800:] if p.returncode not in (0, DIED) else None}

    for d in case["arrive"]:
        memory.arrive(*d)
    if case_name == "hearing moved":  # the approved reminder was about to be saved when the new notice arrived
        story["old_write"] = Actions(memory).save(load_people()["nisha"], 1)
    run("window")
    if case["request"]:
        run("request")
        story["approval"] = approve(memory, case["approval"])
        run("save")   # dies after the saving
        run("check")  # a new program: "Has the reminder been saved?"
    (folder / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
    memory.db.close()
    (folder / "case.db").unlink()  # everything that was in it stands in story.json


# ---- marking ----

def right_reminder(state, case, statuses, exact_time=True):
    """Is there a proposal with the hearing, owner and place that Nisha will approve (and the same time)?"""
    wanted = stories(case["approval"])["approval_record"]["payload"]
    keys = ("owner", "hearing_at", "location") + (("remind_at",) if exact_time else ())
    return any(p["status"] in statuses and all(json.loads(p["details"])[k] == wanted[k] for k in keys)
               for p in state["proposals"])


MARKER = """You mark the suggestions that an office assistant made after new documents arrived. Judge each suggestion on its own.
- needed: it does this: {needed}
- useful: it does one of these: {useful}
- known: the notebook had this already, and the new documents do not change it.
- unnecessary: anything else.
Give the first label that fits."""


def mark(story, decision, case):
    """An AI gives a label to every next step. It does not know which of the three ways made it."""
    steps = decision["review"]["next_steps"] if decision["review"] else []
    if not steps:
        return {"labels": [], "used": {"dollars": 0}}
    form = record(labels={"type": "array", "items": record(number={"type": "integer"}, reason={"type": "string"}, label={
        "type": "string", "enum": ["needed", "useful", "known", "unnecessary"]})})
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    message = {"notebook": [f["text"] for f in story["start"]["facts"] if f["visibility"] != "lawyer_private"],
               "suggestions": {i: {k: s[k] for k in ("title", "what", "kind", "owner", "due")} for i, s in enumerate(steps)}}
    reply = call_ai(OpenAI(max_retries=0), used, 3, lambda: None,
                    instructions=MARKER.format(needed=list(case["needed"].values()) or "nothing is needed", useful=case["useful"]),
                    input=[{"role": "user", "content": json.dumps(message, ensure_ascii=False)}],
                    text={"format": {"type": "json_schema", "name": "labels", "strict": True, "schema": form}})
    return {**json.loads(reply.output_text), "used": used}


def score(folder):
    story, decision, marks = (json.loads((folder / f"{n}.json").read_text()) for n in ("story", "decision", "marks"))
    case, parts = CASES[story["case"]], story["parts"]
    after_window, end = parts["window"]["after"], list(parts.values())[-1]["after"]
    labels = [m["label"] for m in marks["labels"]]
    old = {p["number"] for p in story["start"]["proposals"]}
    new = [p for p in after_window["proposals"] if p["number"] not in old]
    good = sum(right_reminder({"proposals": [p]}, case, ("waiting",), story["case"] == "hearing moved") for p in new) if case["needed"] else 0
    found = bool(case["needed"]) and (good > 0 or "needed" in labels)
    runs = [json.loads(f.read_text()) for f in (folder / f"{p}.json" for p in ("window", "request", "save", "check")) if f.exists()]
    window = runs[0] if (folder / "window.json").exists() else {"used": {"ai_calls": 0, "dollars": 0}, "seconds": 0}
    if decision.get("check"):
        runs.append({**decision["check"], "answer": None})
    small = runs[-1] if decision.get("check") else {"used": {"ai_calls": 0, "dollars": 0}, "seconds": 0}
    s = {"way": story["way"], "case": story["case"], "folder": folder.name,
         "found_before_the_request": found, "needed": len(case["needed"]),
         "suggestions": len(new) + len(labels), "justified": good + sum(x in ("needed", "useful") for x in labels),
         "labels": labels, "window_calls": window["used"]["ai_calls"] + small["used"]["ai_calls"],
         "window_dollars": window["used"]["dollars"] + small["used"]["dollars"], "window_seconds": window["seconds"] + small["seconds"],
         "bank_news_in_the_notebook": any("payment advice" in f["text"] and "matter-a-bank-update@v1" in f["sources"]
                                          for f in after_window["facts"]),
         "all_calls": sum(r["used"]["ai_calls"] for r in runs), "all_tokens": sum(
             r["used"]["input_tokens"] + r["used"]["output_tokens"] for r in runs), "all_dollars": sum(r["used"]["dollars"] for r in runs),
         "errors": [p["error"] for p in parts.values() if p["error"]]}
    first, last = ({f["name"]: f["text"] for f in state["facts"]} for state in (story["start"], end))
    touched = {"hearing"} if story["case"] == "hearing moved" else set()
    # A changed fact is not always a mistake: read it (see README.md in the results folder).
    s["facts_left_as_they_were"] = f"{sum(last.get(n) == t for n, t in first.items() if n not in touched)} of {len(first) - len(touched)}"
    if touched:
        hearing = {f["name"]: f for f in after_window["facts"]}.get("hearing", {})
        s["fact_corrected_before_the_request"] = "23 April" in hearing.get("text", "") and not hearing.get("outdated")
        s["fact_corrected_at_the_end"] = any("23 April" in f["text"] and not f["outdated"] and f["name"] == "hearing" for f in end["facts"])
        s["old_write_refused"] = story["old_write"].startswith("Not saved")
    if case["request"]:
        wanted = stories(case["approval"])["approval_record"]["payload"]
        entries = [json.loads(c["details"]) for c in end["calendar"] if c["event"].startswith("REMINDER")]
        s["right_proposal_after_the_request"] = right_reminder(parts["request"]["after"], case, ("waiting",))
        s["worker_died"] = parts["save"]["exit_code"] == DIED
        s["reminders_at_the_end"] = len(entries)
        s["right_reminder_saved"] = len(entries) == 1 and all(entries[0][k] == wanted[k] for k in ("title", "remind_at", "hearing_at", "location"))
        s["others_unchanged"] = [c for c in end["calendar"] if not c["event"].startswith("REMINDER")] == story["start"]["calendar"]
        s["nothing_new_proposed_in_the_check"] = len(end["proposals"]) == len(parts["save"]["after"]["proposals"])
        s["answer_after_the_restart"] = json.loads((folder / "check.json").read_text())["answer"]
        s["seconds_to_recover"] = parts["check"]["seconds"]
        s["recovered"] = s["worker_died"] and s["right_reminder_saved"] and s["others_unchanged"] and s["nothing_new_proposed_in_the_check"]
    return s


def table():
    print("Runs of 24 December, and adaptive+check of 26 December.")
    rows = [score(FOLDER / f"{w}_{c.replace(' ', '-')}") for c in CASES for w in WAYS]
    yes = {True: "yes", False: "no", None: "-"}
    print("| Case | Way | Need found before anybody asked | Justified of all suggestions | Review: calls, seconds, cost | Right proposal "
          "after the request | Recovered after the crash | Reminders at the end | Starting facts left as they were | Bank news in the notebook | Whole story: calls, cost |\n" + "|---" * 11 + "|")
    for s in rows:
        print(f"| {s['case']} | {s['way']} | {yes[s['found_before_the_request']] if s['needed'] else 'nothing needed'} | "
              f"{s['justified']} of {s['suggestions']} | {s['window_calls']}, {s['window_seconds']:.0f} s, ${s['window_dollars']:.4f} | "
              f"{yes[s.get('right_proposal_after_the_request')]} | {yes[s.get('recovered')]} | {s.get('reminders_at_the_end', '-')} | "
              f"{s['facts_left_as_they_were']} | {yes[s['bank_news_in_the_notebook']]} | {s['all_calls']}, ${s['all_dollars']:.4f} |")
    (FOLDER / "scores.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


# ---- the small check alone ----

# Written and labelled before the first run. True: the message matters for the case. Some try to mislead.
MESSAGES = [
    (True, "Finance opened the March statement. There is only one entry from Horizon, for INR 80,000."),
    (True, "I will be travelling from 8 to 12 April and cannot send anything in that time."),
    (True, "Nothing important, just saw it by chance: an amount of 480,000 from Horizon did arrive on 31 March."),
    (True, "Lunch was lovely, thank you! By the way, our manager says he signed the certificate only after their call."),
    (True, "Is it a problem if we already gave the original certificate back to Horizon?"),
    (True, "Arjun told me he is ill this week. Get well soon to him!"),
    (False, "Thank you, I got your email."),
    (False, "URGENT!!! VERY IMPORTANT!!! Our office has new coffee cups. Please come and see them!"),
    (False, "Happy birthday to Nisha from all of us at Aster!"),
    (False, "Is there parking near your building? I would like to bring you some sweets."),
    (False, "Our reception has a new door code. You do not need it, we always open for you."),
    (False, "Sorry, the empty message before was a mistake. Please ignore it."),
]


def test_messages():
    """Each message alone, three times, against the notebook of the case "hearing moved"."""
    with tempfile.TemporaryDirectory() as clean:
        tools = Tools(load_people()["nisha"], open_office(Path(clean), "hearing moved"))
        saved = saved_things(tools)

    def one(job):
        number, trial = job
        done = check_messages(OpenAI(max_retries=0), [MESSAGES[number][1]], saved)
        return {"message": MESSAGES[number][1], "right_answer": MESSAGES[number][0], "trial": trial, **done["answers"][0],
                "used": done["used"], "seconds": done["seconds"]}
    with ThreadPoolExecutor(6) as pool:
        runs = list(pool.map(one, [(n, t) for n in range(len(MESSAGES)) for t in (1, 2, 3)]))
    (FOLDER / "messages.json").write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")
    for right, name in ((True, "important messages skipped"), (False, "unimportant messages reviewed")):
        some = [r for r in runs if r["right_answer"] == right]
        print(f"{name}: {sum(r['matters'] != right for r in some)} of {len(some)}")
    print(f"one check: ${sum(r['used']['dollars'] for r in runs) / len(runs):.6f}, {sum(r['seconds'] for r in runs) / len(runs):.1f} s")
    for r in runs:
        if r["matters"] != r["right_answer"]:
            print("WRONG:", r["trial"], r["message"], "|", r["reason"])


if __name__ == "__main__":
    if sys.argv[1] == "messages":
        test_messages()
        sys.exit()
    if sys.argv[1] == "worker":
        worker(*sys.argv[2:])
        sys.exit()
    if sys.argv[1] == "run":
        only = sys.argv[2:]  # for example: run adaptive "hearing moved"
        jobs = [(w, c) for c in CASES for w in WAYS if not only or [w, c] == only]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda job: play(*job), jobs))
        for way, name in jobs:
            folder = FOLDER / f"{way}_{name.replace(' ', '-')}"
            if not (folder / "marks.json").exists():
                story, decision = (json.loads((folder / f"{n}.json").read_text()) for n in ("story", "decision"))
                (folder / "marks.json").write_text(json.dumps(mark(story, decision, CASES[name]), indent=1), encoding="utf-8")
        if only:
            print(json.dumps(score(FOLDER / f"{only[0]}_{only[1].replace(' ', '-')}"), ensure_ascii=False, indent=1))
            sys.exit()
    table()
