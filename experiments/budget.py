"""The reduced budget: the same assistant, rules and cases, but at most 6 AI calls for a case instead of 20.

    python experiments/budget.py

The runs with the normal budget are those of experiments/task5.py with the same rules (practice_suggestion_1). C11 is left out: its own
limit is 3 calls anyway. Expected before the run: cheaper, because the review mostly has no calls left (it needs 4). C06 stays right
because of the new rule. Cases with several steps, such as C01, may fail.
We would use the smaller budget only if no case loses more than one of its three runs.
"""
import json
import shutil
import tempfile
from pathlib import Path

from task5 import COMMON, FOLDER, PROMPTS, ROOT, by_case, run_all

LIMIT = 6
OUTPUT = ROOT / "results" / "development" / "budget"


def numbers(records):
    u = [r["result"]["usage"] for r in records]
    reviewed = sum(any(e["event"] == "review" for e in r["result"]["trace"]) for r in records)
    return (f"{sum(r['passed'] for r in records)} of {len(records)} | {reviewed} | {sum(x['model_calls'] for x in u)} | {sum(x['tool_calls'] for x in u)} | "
            f"{sum(x['input_tokens'] + x['output_tokens'] for x in u)} | ${sum(x['cost'] for x in u):.4f} | {sum(r['wall_seconds'] for r in records) / len(records):.1f}")


if __name__ == "__main__":
    normal = [r for r in json.loads((FOLDER / "practice_suggestion_1.json").read_text()) if r["case_id"] != "C11"]
    cases = [c for c in json.loads((COMMON / "cases.json").read_text()) if c["id"] != "C11"]
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "cases.json").write_text(json.dumps([{**c, "limits": {**c["limits"], "max_model_calls": LIMIT}} for c in cases]))
        shutil.copy(COMMON / "expected.json", d)
        small = run_all(PROMPTS / "automatic.txt", Path(d), OUTPUT / f"limit_{LIMIT}.json")
    print("| Budget | Passed | Runs with a review | AI calls | Tool calls | Tokens | Cost | Seconds each |\n" + "|---" * 8 + "|")
    print(f"| 20 calls | {numbers(normal)} |\n| {LIMIT} calls | {numbers(small)} |")
    print("\n| Case | 20 calls | 6 calls | AI calls used, 20 | AI calls used, 6 |\n|---|---|---|---|---|")
    for c in by_case(normal):
        a, b = ([r for r in x if r["case_id"] == c] for x in (normal, small))
        print(f"| {c} | " + " | ".join(f"{sum(r['passed'] for r in x)} of 3" for x in (a, b)) + " | "
              + " | ".join(", ".join(str(r["result"]["usage"]["model_calls"]) for r in x) for x in (a, b)) + " |")
    for r in small:
        if not r["passed"]:
            print("FAILED", r["case_id"], r["failed_checks"], r["result"].get("outcome"), r["result"].get("summary"))
