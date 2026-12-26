"""Task 3: three ways to investigate, on the assignment's questions R01 and R02.

    python experiments/task3.py run     # does the runs that are not there yet, and marks them
    python experiments/task3.py recheck # repeats only the check and the marks, on the saved reports (see README there)
    python experiments/task3.py table [folder]   # shows the results

Only this file reads research/reference_evidence.json, after a run is finished. The marks come from
- code: are the quotes real, were the reference passages used, whose words are they;
- a marker AI: does the finished report state the reference findings, and does it accept or reject the reference claims?
  It does not get the labels ("supported" / "unsupported"). Code compares its answers with them.
"""
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from assistant.guard import load_people  # noqa: E402
from assistant.investigate import check, find, investigate  # noqa: E402
from assistant.memory import Memory  # noqa: E402
from assistant.planner import record  # noqa: E402
from assistant.single_agent import call_ai  # noqa: E402
from assistant.tools import Tools, load_judgments, load_model, read_lines  # noqa: E402

FOLDER = ROOT / "results" / "development" / "task3"
AFTER_FIX = FOLDER / "after_fix"

# name: (way, search settings). The main comparison is the first three. The last two change only the search. They use the
# way "once", because there everything depends on one search.
RUNS = {
    "once": ("once", {}),
    "gaps": ("gaps", {}),
    "sides": ("sides", {}),
    "once, metadata search": ("once", {"search": "metadata"}),
    "once, 5 long results": ("once", {"shown": 5, "passage": 2000}),
}
# What we expect: "sides" finds the most competing evidence and costs the most. "once" is the cheapest and misses the most.

MARKER = """You mark a finished legal report. Use only the report. Do not use your own knowledge of the law or the cases.
For each finding: "yes" if the report says this in substance, "partly" if it says only a part, "no" if it does not.
For each claim: would the report's author agree with it?
"accepts" if the report says or clearly implies it is right; "rejects" if the report says or clearly implies it is wrong or too
strong; "uncertain" if the report says that it is open; "not addressed" if the report has nothing about it."""


def reference(question_id):
    r = json.loads((ROOT / "VAIDH_Agentic_AI_Data_230/research/reference_evidence.json").read_text())
    q = next(q for q in r["questions"] if q["question_id"] == question_id)
    needed = {e for f in q["required_findings"] for e in f["evidence_ids"]}
    return q, [e for e in r["evidence"] if e["evidence_id"] in needed]


def question_text(q):
    text = f"Matter {q['matter']}. {q['question']}"
    if q["seed_document_ids"]:
        text += f"\nThe saved lead is {', '.join(q['seed_document_ids'])}."
    if q.get("offered_passage"):
        o = q["offered_passage"]
        source = next(d for d in read_lines("documents/judgments.jsonl") if d["document_id"] == o["document_id"])
        text += (f"\nSomebody offered this passage as support for the proposition: "
                 f"{o['document_id']}: \"{source['text'][o['start']:o['end']]}\"")
    return text


def office_for(q, folder):
    """A fresh office with only the document versions that belong to this question."""
    memory = Memory(folder / "case.db")
    wanted = {tuple(v.split(":")) for v in q["context_versions"]}
    for document_id, version in wanted:
        memory.arrive(document_id, version)
    with memory.db:
        for d in memory.db.execute("SELECT document_id, version, matter FROM documents").fetchall():
            if d["matter"] == q["matter"] and (d["document_id"], d["version"]) not in wanted:
                memory.db.execute("DELETE FROM documents WHERE document_id=? AND version=?", (d["document_id"], d["version"]))
    return memory


def run_one(name, q):
    way, settings = RUNS[name]
    file = FOLDER / f"{q['question_id']}_{name.replace(', ', '_').replace(' ', '-')}.json"
    if not file.exists():
        with tempfile.TemporaryDirectory() as clean:
            try:
                investigate(OpenAI(max_retries=0), load_people()[q["actor_id"]], question_text(q),
                            office_for(q, Path(clean)), way, file, **settings)
            except Exception as e:  # a failed run is a result too: it is already in the file
                print(name, q["question_id"], "failed:", e)
    run = json.loads(file.read_text())
    if run["report"] and "marks" not in run:
        run["marks"] = mark(run["report"], q["question_id"])
        file.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")


def recheck_one(file):
    """The same investigation, but checked again with the corrected quote finder. The old file stays as it is."""
    run, new_file = json.loads(file.read_text()), AFTER_FIX / file.name
    question = next(q for q in read_lines("research/questions.jsonl") if q["question_id"] == file.name[:3])
    report = run["report"]
    report["claims"] = [{k: c[k] for k in ("claim", "side", "source", "quote")} for c in report["claims"] + report["rejected_claims"]]
    report["conclusion"] = report.pop("conclusion_before_check")
    del report["rejected_claims"], run["marks"]
    with tempfile.TemporaryDirectory() as clean:
        tools = Tools(load_people()[question["actor_id"]], office_for(question, Path(clean)))
        for s in run["steps"]:  # what was opened in the original run
            if s["tool"] in ("read_client_document", "read_judgment") or s["args"].get("role"):
                tools.opened[s["args"]["document_id"]] = True
        run["recheck_used"] = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
        check(OpenAI(max_retries=0), tools, report, run["recheck_used"])
    run["marks"] = mark(report, question["question_id"])
    AFTER_FIX.mkdir(exist_ok=True)
    new_file.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")


def mark(report, question_id):
    ref, _ = reference(question_id)
    findings, claims = [f["finding"] for f in ref["required_findings"]], [c["claim"] for c in ref["checked_claims"]]
    shown = {k: report[k] for k in ("conclusion", "claims", "rejected_claims", "cannot_be_established", "next_enquiries")}
    form = record(
        findings={"type": "array", "items": record(number={"type": "integer"}, words_in_the_report={"type": "string"},
                                                   stated={"type": "string", "enum": ["yes", "partly", "no"]})},
        claims={"type": "array", "items": record(number={"type": "integer"}, words_in_the_report={"type": "string"}, decision={
            "type": "string", "enum": ["accepts", "rejects", "uncertain", "not addressed"]})})
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    message = json.dumps({"report": shown, "findings": dict(enumerate(findings)), "claims": dict(enumerate(claims))},
                         ensure_ascii=False)
    reply = call_ai(OpenAI(max_retries=0), used, 3, lambda: None, instructions=MARKER, input=[{"role": "user", "content": message}],
                    text={"format": {"type": "json_schema", "name": "marks", "strict": True, "schema": form}})
    return {**json.loads(reply.output_text), "used": used}


def score(run, question_id):
    ref, evidence = reference(question_id)
    report, marks = run["report"], run["marks"]
    stated = {f["number"]: f["stated"] for f in marks["findings"]}
    decided = {c["number"]: c["decision"] for c in marks["claims"]}
    right = [i for i, c in enumerate(ref["checked_claims"]) if c["label"] == "supported"]
    wrong = [i for i, c in enumerate(ref["checked_claims"]) if c["label"] != "supported"]
    written = report["claims"] + report["rejected_claims"]
    cited = {c["source"] for c in report["claims"]}

    def same_place(e):
        """A published quote stands in the reference passage, or right next to it (300 characters)."""
        judgment = load_judgments().get(e["document_id"])
        there = judgment and find(e["text"], judgment["text"])
        quotes = [find(c["quote"], judgment["text"]) for c in report["claims"] if c["source"] == e["document_id"]] if there else []
        return any(p and p[0] <= there[1] + 300 and there[0] <= p[1] + 300 for p in quotes)
    court = [e for e in evidence if e["document_id"].startswith("sc-")]
    return {
        "findings": sum(stated.get(i) == "yes" for i in range(len(ref["required_findings"]))),
        "findings_partly": sum(stated.get(i) == "partly" for i in range(len(ref["required_findings"]))),
        "findings_total": len(ref["required_findings"]),
        "wrong_accepted": sum(decided.get(i) == "accepts" for i in wrong), "wrong_total": len(wrong),
        "right_not_accepted": sum(decided.get(i) != "accepts" for i in right), "right_total": len(right),
        "reference_judgments_cited": len({e["document_id"] for e in court} & cited),
        "reference_judgments": len({e["document_id"] for e in court}),
        "reference_passages_used": sum(map(same_place, court)), "reference_passages": len(court),
        "links_followed": sum({e["from"], e["to"]} <= cited for e in ref["citation_edges"]), "links": len(ref["citation_edges"]),
        "claims_written": len(written), "claims_published": len(report["claims"]),
        "quotes_not_real": sum(c["reason"] == "The quote is not in this source." for c in report["rejected_claims"]),
        "sides": Counter(c["side"] for c in report["claims"]), "speakers": Counter(c["speaker"] for c in report["claims"]),
        "judgments_cited": len([c for c in cited if c.startswith("sc-")]),
        "tools": Counter(s["tool"] + (f":{s['args'].get('analysis')}" if s["tool"] == "read_analysis" else "") for s in run["steps"]),
        "ai_calls": run["used"]["ai_calls"], "tokens": run["used"]["input_tokens"] + run["used"]["output_tokens"],
        "seconds": run["seconds"], "dollars": run["used"]["dollars"], "marking_dollars": marks["used"]["dollars"]}


def table(folder=FOLDER):
    print("| Way | Question | Findings stated (+ partly) | Wrong claims accepted | Right claims not accepted | Reference judgments "
          "cited | Reference passages used | Links followed | Claims published of written | Quotes not real | AI calls | Tokens | "
          "Seconds | Cost |\n" + "|---" * 14 + "|")
    rows = []
    for name in RUNS:
        for question_id in ("R01", "R02"):
            file = folder / f"{question_id}_{name.replace(', ', '_').replace(' ', '-')}.json"
            run = json.loads(file.read_text())
            if not run["report"]:
                print(f"| {name} | {question_id} | FAILED: {run['error']} |")
                continue
            s = score(run, question_id)
            rows.append({"run": name, "question": question_id, "file": file.name, **s})
            print(f"| {name} | {question_id} | {s['findings']} (+{s['findings_partly']}) of {s['findings_total']} | "
                  f"{s['wrong_accepted']} of {s['wrong_total']} | {s['right_not_accepted']} of {s['right_total']} | "
                  f"{s['reference_judgments_cited']} of {s['reference_judgments']} | {s['reference_passages_used']} of "
                  f"{s['reference_passages']} | {s['links_followed']} of {s['links']} | {s['claims_published']} of "
                  f"{s['claims_written']} | {s['quotes_not_real']} | {s['ai_calls']} | {s['tokens']} | {s['seconds']:.0f} | "
                  f"{s['dollars']:.4f} |")
    (folder / "scores.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        load_model().encode("warm up")  # loading the search model is not part of the measured time
        questions = [q for q in read_lines("research/questions.jsonl") if q["question_id"] in ("R01", "R02")]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda job: run_one(*job), [(name, q) for name in RUNS for q in questions]))
    if sys.argv[1] == "recheck":
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(recheck_one, sorted(FOLDER.glob("R0*.json"))))
    table(Path(sys.argv[2]) if len(sys.argv) > 2 else AFTER_FIX if sys.argv[1] == "recheck" else FOLDER)
