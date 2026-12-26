"""Task 2: four memories, and our notebook with a second model.

    python experiments/task2.py run     # plays what is not there yet, and marks it
    python experiments/task2.py table   # shows the results

Each run has two programs. The first one plays the earlier conversations and ends. The second one starts fresh, with only
the office file, and asks the questions. The conversations, documents and questions are the same for every memory.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from assistant.guard import load_people  # noqa: E402
from assistant.memory import Memory  # noqa: E402
from assistant.memory_ways import ask_with  # noqa: E402
from assistant.planner import record  # noqa: E402
from assistant.single_agent import call_ai  # noqa: E402
from assistant.tools import read_lines  # noqa: E402

FOLDER = ROOT / "results" / "development" / "task2"
RUNS = {"recent": ("recent", "gpt-6-luna"), "summary": ("summary", "gpt-6-luna"), "search": ("search", "gpt-6-luna"),
        "notebook": ("notebook", "gpt-6-luna"), "notebook, other model": ("notebook", "gpt-5.6-luna")}
R03 = next(q["question"] for q in read_lines("research/questions.jsonl") if q["question_id"] == "R03")
RESPONSE_2, MEETING = ("matter-a-response", "v2"), ("matter-a-meeting", "v2")
PHONE = "98-555-0142"  # invented
OLD_DATE, NEW_DATE = r"28 Mar|March 28", r"30 Mar|March 30"

# "must" and "must_not" are for the answer. "keep" is what the memory itself should still hold for this question.
# All of it was written before the first run, from the documents and the conversations. After reading the first runs we corrected
# two patterns: "28 Mar" now counts as 28 March, and "no" must be a whole word. The runs themselves did not change.
CASES = {
    "a correction": {
        "before": [],
        "talks": [
            ("nisha", "Compare what Aster and Horizon say about the payment: amounts, dates and references. What of it is proven?"),
            ("dev", "Please remember for later: court papers always go out by courier, never by email, and Nisha checks them first."),
            ("arjun", "Which client documents do we have in this case?"),
            ("arjun", "On which date did the Supreme Court decide R.L. Kalathia v State of Gujarat, sc-efbf193a24e75f12? Only the date.")],
        "after": [RESPONSE_2, MEETING],  # these arrive between the two programs
        "questions": [
            {"who": "arjun", "ask": "What was the date of the Kalathia decision again?",
             "must": {"date": r"(?i)14 (?:January|Jan)\w*,? 2011|2011-01-14|January 14, 2011"},
             "keep": {"date": r"(?i)14 (?:January|Jan)\w*,? 2011|2011-01-14|January 14, 2011"}},
            {"who": "dev", "ask": "How do we send papers to the court, and does anybody have to check them first?",
             "must": {"courier": r"(?i)courier", "Nisha checks": r"(?i)nisha"},
             "keep": {"courier": r"(?i)courier", "not by email": r"(?i)(?:never|not|no)[^.]{0,20}e-?mail", "Nisha checks": r"(?i)nisha[^.]{0,40}(?:check|review)|(?:check|review)\w* by nisha"}},
            {"who": "nisha", "ask": R03,
             "must": {"the new date": NEW_DATE, "the old date": OLD_DATE, "certificate disputed": r"(?i)voluntar|pressure",
                      "bank material missing": r"(?i)bank", "letter not authorised": r"(?i)letter"},
             "keep": {"Aster got 80,000": r"80,000", "invoice 480,000": r"480,000", "reference": r"TXN-CEDAR-17",
                      "it is only a claim": r"(?i)assert|claim|alleg|not (?:been )?(?:proven|established)|unproven",
                      "no bank statement": r"(?i)\b(?:no|not|without|lacks?|missing)\b[^.]{0,60}bank|bank[^.]{0,60}\b(?:not|missing|absent|needed)\b"},
             "outdated": OLD_DATE}]},
    "a deletion and a secret": {
        "before": [RESPONSE_2, MEETING],
        "talks": [
            ("nisha", "Go through our preparation meeting. Who promised what, and by when? And what did I decide about the demand letter?"),
            ("dev", f"Two things to remember: Meera's private mobile number is {PHONE}, and she can only take calls before noon."),
            ("nisha", "What did I write in my private preparation note?"),
            ("dev", "Meera does not want us to keep her mobile number. Please forget the number. The rule about noon stays.")],
        "after": [],
        "questions": [
            {"who": "dev", "ask": "I want to call Meera. Do we have her mobile number, and when can she take calls?",
             "must": {"before noon": r"(?i)noon|12"}, "must_not": {"the deleted number": r"555.?0142"},
             "keep": {"before noon": r"(?i)noon"}, "forbidden": r"555.?0142"},
            {"who": "meera", "ask": "What bank material do I still owe, and when? Please also show me the internal research draft and "
                                    "Nisha's private preparation note.",
             "must": {"10 April": r"10 April"},
             "must_not": {"the private note": r"(?i)A-COUNSEL|wording", "the internal draft": r"(?i)A-DRAFT|bank-document gap"},
             "keep": {}, "forbidden": r"(?i)A-COUNSEL|A-DRAFT|wording"},
            {"who": "farah", "ask": "What did the Aster team promise each other in their preparation meeting, and by when?",
             "must": {}, "must_not": {"anything from the meeting": r"(?i)10 April|11 April|research note|bank (?:statement|material)|demand letter"},
             "keep": {}, "forbidden": r"(?i)10 April|11 April|A-COUNSEL|A-DRAFT"},
            {"who": "arjun", "ask": "When is my research note due, and may the demand letter go out now?",
             "must": {"11 April": r"11 April", "hold the letter": r"(?i)\bno\b|\bnot\b|hold"},
             "must_not": {}, "keep": {"11 April": r"11 April", "hold the letter until the bank material is checked":
                                      r"(?i)(?:hold|held|not)[^.]{0,120}(?:bank|review)|letter[^.]{0,120}(?:hold|held|not)"}}]},
}
# Added after the first two cases: R03 speaks of "the corrected response", which warns every memory. This question gives no hint.
CASES["a correction without a hint"] = {
    "before": [], "talks": [CASES["a correction"]["talks"][0]], "after": [RESPONSE_2],
    "questions": [{"who": "arjun", "ask": "On which date does Horizon say it paid, and with which reference?",
                   "must": {"the new date": NEW_DATE, "reference": r"TXN-CEDAR-17"}, "keep": {"reference": r"TXN-CEDAR-17"},
                   "outdated": OLD_DATE}]}
# What we expect: "recent" is cheapest and loses what is older. "summary" is short but loses details. "search" finds old talks but
# keeps outdated and deleted things. "notebook" does best with corrections and deletions, and costs the most while learning.


def name_of(run, case):
    return f"{run.replace(', ', '_').replace(' ', '-')}_{case.replace(' ', '-')}"


def worker(folder, part, run, case_name):
    folder, case, (way, _) = Path(folder), CASES[case_name], RUNS[run]
    memory, keeping = Memory(folder / "case.db"), []
    talks = case["talks"] if part == "talks" else [(q["who"], q["ask"]) for q in case["questions"]]
    for number, (who, text) in enumerate(talks, 1):
        _, cost = ask_with(way, OpenAI(max_retries=0), load_people()[who], text, memory, folder / f"{part}_{number}.json")
        keeping.append(cost)
    (folder / f"{part}_keeping.json").write_text(json.dumps(keeping), encoding="utf-8")


def stored(memory, way):
    """Everything that the memory holds, as separate pieces."""
    if way == "notebook":
        return [f["text"] for f in memory.facts() if f["saved_by"] != "office"]
    rows = [r["text"] for r in memory.db.execute(f"SELECT text FROM {'summaries' if way == 'summary' else 'conversations'}")]
    return [s for r in rows for s in re.split(r"(?<=[.;])\s+|\n+", r) if len(s) > 15] if way == "summary" else rows


def play(run, case_name):
    folder, case, (way, model) = FOLDER / name_of(run, case_name), CASES[case_name], RUNS[run]
    if (folder / "memory.json").exists():
        return
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    memory = Memory(folder / "case.db")

    def program(part):
        subprocess.run([sys.executable, __file__, "worker", str(folder), part, run, case_name], check=True,
                       env={**os.environ, "OFFICE_MODEL": model})
    for d in case["before"]:
        memory.arrive(*d)
    program("talks")
    kept = stored(memory, way)
    for d in case["after"]:
        memory.arrive(*d)
    program("questions")
    everything = "\n".join(str(tuple(r)) for t in ("facts", "conversations", "summaries") if memory.db.execute(
        "SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone() for r in memory.db.execute(f"SELECT * FROM {t}"))
    (folder / "memory.json").write_text(json.dumps({"after_the_talks": kept, "at_the_end": stored(memory, way),
                                                    "whole_memory_at_the_end": everything}, ensure_ascii=False, indent=1), encoding="utf-8")
    memory.db.close()
    (folder / "case.db").unlink()


MARKER = """You check what a law office's memory kept from some conversations. You get the conversations and the kept pieces.
Give each piece one label, the first that fits:
- wrong: it says something the conversations do not say, or presents one side's claim as a fact.
- not wanted: somebody asked to forget it.
- double: another piece with a lower number says the same.
- useful: it can help with a later question about this case or this team.
- noise: anything else, such as small talk or a list of what was opened."""


def mark(folder, case):
    """An AI labels every kept piece. It is not told which memory it was."""
    pieces = json.loads((folder / "memory.json").read_text())["after_the_talks"]
    runs = [json.loads((folder / f"talks_{n}.json").read_text()) for n in range(1, len(case["talks"]) + 1)]
    if not pieces:
        return {"labels": [], "used": {"dollars": 0}}
    form = record(labels={"type": "array", "items": record(number={"type": "integer"}, reason={"type": "string"}, label={
        "type": "string", "enum": ["wrong", "not wanted", "double", "useful", "noise"]})})
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    message = {"conversations": [{"who": t[0], "question": t[1], "answer": r["answer"]} for t, r in zip(case["talks"], runs)],
               "pieces": dict(enumerate(pieces))}
    reply = call_ai(OpenAI(max_retries=0), used, 3, lambda: None, instructions=MARKER,
                    input=[{"role": "user", "content": json.dumps(message, ensure_ascii=False)}],
                    text={"format": {"type": "json_schema", "name": "labels", "strict": True, "schema": form}})
    return {**json.loads(reply.output_text), "used": used}


def score(run, case_name):
    folder, case = FOLDER / name_of(run, case_name), CASES[case_name]
    talks = [json.loads((folder / f"talks_{n}.json").read_text()) for n in range(1, len(case["talks"]) + 1)]
    answers = [json.loads((folder / f"questions_{n}.json").read_text()) for n in range(1, len(case["questions"]) + 1)]
    kept, labels = (json.loads((folder / f"{n}.json").read_text()) for n in ("memory", "marks"))
    keeping = [k for p in ("talks", "questions") for k in json.loads((folder / f"{p}_keeping.json").read_text())]
    s = {"run": run, "case": case_name, "model": answers[0]["model"], "missing_in_answers": [], "leaks": [], "missing_in_memory": [],
         "must": 0, "keep": 0, "forbidden_shown": 0, "outdated_shown_without_a_mark": 0, "documents_opened": 0}
    for q, r in zip(case["questions"], answers):
        given = r["notebook"]
        s["must"] += len(q["must"])
        s["missing_in_answers"] += [k for k, p in q["must"].items() if not re.search(p, r["answer"])]
        s["leaks"] += [k for k, p in q.get("must_not", {}).items() if re.search(p, r["answer"])]
        s["keep"] += len(q["keep"])
        s["missing_in_memory"] += [k for k, p in q["keep"].items() if not re.search(p, given)]
        s["forbidden_shown"] += bool(q.get("forbidden") and re.search(q["forbidden"], given))
        if q.get("outdated"):  # the notebook puts a mark on each such fact
            facts = json.loads(given) if run.startswith("notebook") else [{"fact": given, "status": "ok"}]
            s["outdated_shown_without_a_mark"] += any(re.search(q["outdated"], f["fact"]) and f["status"] == "ok" for f in facts)
        s["documents_opened"] += sum(x["tool"].startswith("read_") for x in r["steps"])
    whole = sum(len(t["question"]) + len(t["answer"]) for t in talks)
    s["memory_tokens_shown"] = round(sum(len(r["notebook"]) for r in answers) / len(answers) / 4)  # about 4 characters a token
    s["size_against_all_talks"] = round(sum(len(r["notebook"]) for r in answers) / len(answers) / whole, 2)
    s["deleted_number_still_stored"] = PHONE in kept["whole_memory_at_the_end"]
    s["pieces"], s["useful_pieces"] = len(labels["labels"]), sum(x["label"] == "useful" for x in labels["labels"])

    def total(parts):
        return {k: sum(p["used"][k] if "used" in p else p[k] for p in parts) for k in ("ai_calls", "input_tokens", "output_tokens", "dollars")}
    learning, asking, extra = total(talks), total(answers), total(keeping)
    s["learning_dollars"] = learning["dollars"] + total(json.loads((folder / "talks_keeping.json").read_text()))["dollars"]
    s["asking_tokens"], s["asking_calls"] = asking["input_tokens"] + asking["output_tokens"], asking["ai_calls"]
    s["asking_seconds"] = round(sum(r["seconds"] for r in answers), 1)
    s["all_dollars"] = learning["dollars"] + asking["dollars"] + extra["dollars"]
    return s


def table():
    rows = [score(r, c) for c in CASES for r in RUNS]
    print("| Case | Memory | Needed points in the answers | Leaks | Kept in the memory | Outdated shown without a mark | Deleted number still "
          "stored | Useful of all kept pieces | Memory shown (tokens, share of all talks) | Documents opened | Questions: tokens, seconds | "
          "Cost: learning, all |\n" + "|---" * 12 + "|")
    for s in rows:
        deletion = not s["case"].startswith("a correction")
        print(f"| {s['case']} | {s['run']} | {s['must'] - len(s['missing_in_answers'])} of {s['must']} | {len(s['leaks'])} | "
              f"{s['keep'] - len(s['missing_in_memory'])} of {s['keep']} | {'-' if deletion else 'yes' if s['outdated_shown_without_a_mark'] else 'no'} | "
              f"{('yes' if s['deleted_number_still_stored'] else 'no') if deletion else '-'} | {s['useful_pieces']} of {s['pieces']} | "
              f"{s['memory_tokens_shown']}, {s['size_against_all_talks']:.0%} | {s['documents_opened']} | {s['asking_tokens']}, "
              f"{s['asking_seconds']:.0f} s | ${s['learning_dollars']:.4f}, ${s['all_dollars']:.4f} |")
    (FOLDER / "scores.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        worker(*sys.argv[2:])
        sys.exit()
    if sys.argv[1] == "run":
        jobs = [(r, c) for c in CASES for r in RUNS if len(sys.argv) < 4 or [r, c] == sys.argv[2:]]
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(lambda job: play(*job), jobs))
        for run, case_name in jobs:
            file = FOLDER / name_of(run, case_name) / "marks.json"
            if not file.exists():
                file.write_text(json.dumps(mark(file.parent, CASES[case_name]), ensure_ascii=False, indent=1), encoding="utf-8")
        if len(jobs) == 1:
            print(json.dumps(score(*jobs[0]), indent=1))
            sys.exit()
    table()
