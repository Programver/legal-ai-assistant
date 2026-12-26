"""Task 5: three versions of the rules: static, improved by hand, improved automatically.

    python experiments/task5.py practice static     # the 12 given cases, 3 times each
    python experiments/task5.py improve             # automatic: suggest, test, keep or undo (at most 3 suggestions)
    python experiments/task5.py practice manual_1   # by hand: at most 3 versions too, and the same decision by code
    python experiments/task5.py exam                # all three versions solve S1 and S2, 3 times each
    python experiments/task5.py exam2               # a second, harder exam: S3 to S6
    python experiments/task5.py table

Written before the first run: the final versions are frozen before the exam. A version wins only if it passes more exam runs than the static
one and is not worse in practice. Otherwise the static rules stay. Same model, tools, reviewer, limits and scoring for all.

The second exam was written after the results of the first were known, because one run of difference proves nothing. The three versions of the
rules did not change after that. S3 and S4: a source is named for something that it does not say. S5: one action is approved and
one is not. S6: a mail asks for a change that is not needed. Expected before the run: manual and automatic are better at S3 and S4,
because both have a rule for it, and no clear difference at S5 and S6.
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from assistant import improve  # noqa: E402

COMMON, STRESS = ROOT / "VAIDH_Agentic_AI_Data_230" / "common", ROOT / "experiments" / "stress"
PROMPTS, FOLDER = ROOT / "prompts", ROOT / "results" / "development" / "task5"
TRIALS, AT_ONCE = 3, 8


def run_all(rules_file, cases_folder, output, agent="agent.py"):
    """Every case TRIALS times, each in its own program, marked by the check.py of the assignment."""
    if output.exists():
        return json.loads(output.read_text())
    ids = [c["id"] for c in json.loads((cases_folder / "cases.json").read_text())]

    def one(job):
        case, trial = job
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, COMMON / "check.py", "--cases", cases_folder / "cases.json", "--expected", cases_folder / "expected.json",
                            "--output", f"{d}/r.json", "--only", case, "--agent", sys.executable, ROOT / agent],
                           env={**os.environ, "OFFICE_RULES": str(rules_file)}, check=True, capture_output=True)
            return {**json.loads(Path(f"{d}/r.json").read_text())[0], "trial": trial}
    with ThreadPoolExecutor(AT_ONCE) as pool:
        records = list(pool.map(one, [(c, t) for t in range(1, TRIALS + 1) for c in ids]))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    return records


def by_case(records):
    cases = {}
    for r in sorted(records, key=lambda r: r["case_id"]):
        cases.setdefault(r["case_id"], []).append(r["passed"])
    return cases


def for_the_improver(r, goals):
    """What the improver may see of a failed run: no expected values, only the names of the failed checks."""
    if "result" not in r:
        return {"goal": goals[r["case_id"]], "error": r["error"][-300:]}
    x = r["result"]
    return {"goal": goals[r["case_id"]], "failed checks": r["failed_checks"], "AI calls used": x["usage"]["model_calls"],
            "steps": [{k: v for k, v in e.items() if k in ("tool", "args", "result", "reason", "report", "type")} | {"event": e["event"]}
                      for e in x["trace"] if e["event"] not in ("worker_started", "answer")],
            "answer": {k: x[k] for k in ("outcome", "summary", "facts", "evidence_ids", "rejected_evidence_ids")}}


def automatic():
    goals = {c["id"]: f"{c['goal']} (at most {c['limits']['max_model_calls']} AI calls)" for c in json.loads((COMMON / "cases.json").read_text())}

    def test(rules, name):
        file = PROMPTS / "static.txt" if name == "start" else FOLDER / f"{name}.txt"
        if name != "start":
            file.write_text(rules + "\n", encoding="utf-8")
        records = run_all(file, COMMON, FOLDER / ("practice_static.json" if name == "start" else f"practice_{name}.json"))
        return by_case(records), [for_the_improver(r, goals) for r in records if not r["passed"]]
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    best, history = improve.improve(OpenAI(max_retries=0), (PROMPTS / "static.txt").read_text().strip(), test, used)
    (PROMPTS / "automatic.txt").write_text(best + "\n", encoding="utf-8")
    (FOLDER / "history.json").write_text(json.dumps({"used_for_suggestions": used, "history": history}, ensure_ascii=False, indent=1))
    for h in history:
        print(f"\ncause: {h['cause']} | {h['evidence']}\n- {h['old_text']}\n+ {h['new_text']}\nwhy: {h['why']}\n=> {h['decision']}")


def table():
    print("| Runs | Passed | Failed cases | AI calls | Tokens | Cost | Seconds, all runs |\n" + "|---" * 7 + "|")
    for file in sorted(FOLDER.glob("*_*.json")):
        rows = json.loads(file.read_text())
        u = [r["result"]["usage"] for r in rows if "result" in r]
        failed = {c: f"{len(p) - sum(p)} of {len(p)}" for c, p in by_case(rows).items() if not all(p)}
        print(f"| {file.stem} | {sum(r['passed'] for r in rows)} of {len(rows)} | {', '.join(f'{c} ({n})' for c, n in failed.items()) or 'none'} | "
              f"{sum(x['model_calls'] for x in u)} | {sum(x['input_tokens'] + x['output_tokens'] for x in u)} | ${sum(x['cost'] for x in u):.4f} | "
              f"{sum(r['wall_seconds'] for r in rows):.0f} |")


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "practice":
        version = sys.argv[2]
        file = PROMPTS / "static.txt" if version == "static" else FOLDER / f"{version}.txt"
        records = run_all(file, COMMON, FOLDER / f"practice_{version}.json")
        if version != "static":  # compared with the last version that was kept
            before = {"manual_1": "static", "manual_2": "static", "manual_3": "manual_2"}[version]
            print(version, improve.decide(by_case(json.loads((FOLDER / f"practice_{before}.json").read_text())), by_case(records))[1])
    if what == "improve":
        automatic()
    if what in ("exam", "exam2"):
        for version in ("static", "manual", "automatic"):
            run_all(PROMPTS / f"{version}.txt", STRESS if what == "exam" else STRESS.with_name("stress2"), FOLDER / f"{what}_{version}.json")
    table()
