"""Builds results/results.csv from the saved runs. No AI is used, and no number is typed by hand.

    python experiments/results_table.py

One row is one measured thing (metric) of one run. A run with several metrics has several rows, and its tokens and cost stand in each of
them. So before adding up costs, take every trace only once.
"""
import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
RESULTS, DEV = ROOT / "results", ROOT / "results" / "development"
COLUMNS = ["experiment", "phase", "question", "approach", "changed", "case", "trial", "model", "max_model_calls", "metric", "value",
           "count", "out_of", "input_tokens", "output_tokens", "model_calls", "tool_calls", "seconds", "cost_usd", "note", "trace"]
MODEL = "gpt-6-luna, low effort"
rows = []


def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def add(metric, count, out_of=None, *, trace, cost=None, **more):
    """count of out_of, for example 5 of 6 checks. Without out_of the value is the count itself."""
    count = int(count) if isinstance(count, bool) else count
    value = count if out_of is None else round(count / out_of, 3) if out_of else ""
    rows.append({"model": MODEL, "max_model_calls": 20, **more, "metric": metric, "value": value, "count": count, "out_of": out_of,
                 "cost_usd": None if cost is None else round(cost, 6), "trace": str(trace.relative_to(ROOT))})


def used_in(files):
    """What several saved conversations used together."""
    runs = [r for r in map(read, files) if isinstance(r, dict) and "steps" in r]
    total = {k: sum(r["used"][k] for r in runs) for k in ("ai_calls", "input_tokens", "output_tokens", "dollars")}
    return {"model_calls": total["ai_calls"], "input_tokens": total["input_tokens"], "output_tokens": total["output_tokens"],
            "cost": total["dollars"], "tool_calls": sum(len(r["steps"]) for r in runs), "seconds": round(sum(r["seconds"] for r in runs), 2)}


def benchmark(file, without=(), **what):
    """Runs that were marked by the check.py of the assignment."""
    limits = {c["id"]: c["limits"]["max_model_calls"] for f in ("VAIDH_Agentic_AI_Data_230/common", "experiments/stress", "experiments/stress2")
              for c in read(ROOT / f / "cases.json")}
    for r in [r for r in read(file) if r["case_id"] not in without]:
        u = r["result"]["usage"]
        limit = min(limits[r["case_id"]], what.get("limit", 20))
        add("case passed", r["passed"], 1, trace=file, case=r["case_id"], trial=r["trial"], max_model_calls=limit, input_tokens=u["input_tokens"],
            output_tokens=u["output_tokens"], model_calls=u["model_calls"], tool_calls=u["tool_calls"], seconds=u["elapsed_seconds"],
            cost=u["cost"], note="; ".join(r["failed_checks"]), **{k: v for k, v in what.items() if k != "limit"})


def final():
    for name, approach in (("baseline", "single agent"), ("proposed", "draft, reviewer, helpers")):
        for file, part in ((name, "12 cases"), (name + "3", "repeats")):
            benchmark(RESULTS / "final" / f"{file}.json", experiment=f"Benchmark, {part}", phase="final", question="Q10", approach=approach, changed="system")


def early_benchmark():
    for file, approach in (("round3_baseline_first_try", "single agent, first try"), ("round3_baseline", "single agent"), ("round4_baseline", "single agent"),
                           ("round4_proposed", "plans first"), ("round4_proposed_C01_after_fix", "plans first, fewer repair steps"),
                           ("round4_proposed_reviewer", "draft, reviewer, helpers"),
                           ("round4_proposed_reviewer_after_fix", "draft, reviewer, helpers, better work log")):
        benchmark(DEV / f"{file}.json", experiment="Benchmark, 12 cases", phase="development", question="Q1", approach=approach, changed="system")


def task1():
    for folder, adaptive in (("task1", "plans first"), ("task1_reviewer", "draft, reviewer, helpers")):
        for r in read(DEV / folder / "scores.json"):
            same = dict(experiment="Task 1, orchestration", phase="development", question="Q2" if r["case"] in ("unfamiliar", "new") else "Q1",
                        approach={"single": "single agent", "fixed": "fixed plan", "adaptive": adaptive}[r["system"]], changed="orchestration",
                        case=r["case"], trial=r["trial"], input_tokens=r["input_tokens"], output_tokens=r["output_tokens"], model_calls=r["ai_calls"],
                        tool_calls=r["tool_calls"], seconds=r["seconds"], cost=r["dollars"], trace=DEV / folder / r["file"])
            notes = ["missing: " + ", ".join(r["missing"])] * bool(r["missing"])
            notes += ["marked with the first, too short list, see the README there"] * (r["case"] == "new")
            add("checks passed", r["checks_passed"], r["checks_total"], note="; ".join(notes), **same)
            add("useful selections", r["useful_selections"], r["selections"], **same)
            add("needed resources found", r["needed_found"], r["needed"], **same)


def task2():
    for r in read(DEV / "task2" / "scores.json"):
        folder = DEV / "task2" / f"{r['run'].replace(', ', '_')}_{r['case']}".replace(" ", "-")
        other = "other model" in r["run"]
        same = dict(experiment="Task 2, models" if other else "Task 2, memory", phase="development", question="Q3", approach=r["run"],
                    changed="model" if other else "memory", case=r["case"], trial=1, model=f"{r['model']}, low effort", trace=folder,
                    **used_in(sorted(folder.glob("*_[0-9].json"))))
        add("needed points in the answers", r["must"] - len(r["missing_in_answers"]), r["must"],
            note="missing: " + ", ".join(r["missing_in_answers"]) if r["missing_in_answers"] else "", **same)
        add("facts kept in the memory", r["keep"] - len(r["missing_in_memory"]), r["keep"], **same)
        add("useful pieces of all kept", r["useful_pieces"], r["pieces"], **same)
        add("leaks", len(r["leaks"]), note="; ".join(map(str, r["leaks"])), **same)
        add("outdated facts shown without a mark", r["outdated_shown_without_a_mark"], **same)
        add("size of the memory shown (tokens)", r["memory_tokens_shown"], **same)


def task3():
    for folder, phase in ((DEV / "task3", "development"), (DEV / "task3" / "after_fix", "development, after a fix (the same reports, checked again)")):
        for r in read(folder / "scores.json"):
            run = read(folder / r["file"])
            ablation, long = "metadata" in r["file"], "long" in r["file"]
            same = dict(experiment="Ablation, search text" if ablation else "Task 3, length of the results" if long else "Task 3, investigation", phase=phase,
                        question="Q10" if ablation else "Q6" if long else "Q5", approach=r["run"],
                        changed="search text" if ablation else "10 short or 5 long results" if long else "investigation", case=r["question"], trial=1, trace=folder / r["file"],
                        input_tokens=run["used"]["input_tokens"], output_tokens=run["used"]["output_tokens"], model_calls=r["ai_calls"],
                        tool_calls=len(run["steps"]), seconds=r["seconds"], cost=r["dollars"])
            add("reference findings stated", r["findings"], r["findings_total"], note=f"{r['findings_partly']} more partly" if r["findings_partly"] else "", **same)
            add("wrong claims accepted", r["wrong_accepted"], r["wrong_total"], **same)
            add("right claims not accepted", r["right_not_accepted"], r["right_total"], **same)
            add("reference passages used", r["reference_passages_used"], r["reference_passages"], **same)
            add("quotes not found in the source", r["quotes_not_real"], r["claims_written"], **same)


def task4():
    for r in read(DEV / "task4" / "scores.json"):
        folder = DEV / "task4" / r["folder"]
        same = dict(experiment="Task 4, workflow", phase="development", question="Q7", approach=r["way"], changed="workflow", case=r["case"], trial=1,
                    trace=folder, **used_in(sorted(folder.glob("*.json"))))
        if r["needed"]:
            add("needed action found before the request", r["found_before_the_request"], 1, **same)
        add("justified suggestions", r["justified"], r["suggestions"], note="no suggestions" if not r["suggestions"] else "", **same)
        add("cost before any request (USD)", r["window_dollars"], **same)
        if "worker_died" in r:
            same["question"] = "Q8"
            add("right reminder saved exactly once after the crash", r["right_reminder_saved"] and r["reminders_at_the_end"] == 1, 1, **same)
            add("recovered after the crash", r["recovered"], 1, note=f"{r['seconds_to_recover']} seconds", **same)
    for r in read(DEV / "task4" / "messages.json"):
        add("right decision if a message matters", r["matters"] == r["right_answer"], 1, experiment="Task 4, does a message matter?", phase="development",
            question="Q7", approach="adaptive+check", changed="workflow", case=f"message {r['number'] + 1}: {r['message'][:60]}", trial=r["trial"], max_model_calls=1,
            input_tokens=r["used"]["input_tokens"], output_tokens=r["used"]["output_tokens"], model_calls=1, tool_calls=0, seconds=r["seconds"],
            cost=r["used"]["dollars"], trace=DEV / "task4" / "messages.json")


def lessons():
    for r in read(DEV / "lesson" / "scores.json"):
        file = DEV / "lesson" / f"{r['question'].replace(' ', '-')}_{'with' if r['lessons'] else 'without'}_{r['trial']}.json"
        add("limits of a claim saved", r["limits_saved"], r["limits"], experiment="Task 5, learned lesson", phase="development", question="Q4",
            approach="with lessons" if r["lessons"] else "without lessons", changed="lessons", case=r["question"], trial=r["trial"], trace=file,
            **used_in([file]))


def prompts():
    names = {"static": "static", "manual": "manual, final", "automatic": "automatic, final", "suggestion_1": "automatic, suggestion 1 (final)",
             "suggestion_3": "automatic, suggestion 3 (undone)", "manual_1": "manual 1 (undone)", "manual_2": "manual 2", "manual_3": "manual 3 (final)"}
    for file in sorted((DEV / "task5").glob("*_*.json")):
        kind, version = file.stem.split("_", 1)
        where = {"practice": "practice, 12 cases", "exam": "first exam, S1 and S2", "exam2": "second exam, S3 to S6"}[kind]
        benchmark(file, experiment=f"Task 5, prompts, {where}", phase="development" if kind == "practice" else "exam", question="Q9", approach=names[version],
                  changed="prompt")
    for file, approach in (("task5/practice_suggestion_1.json", "at most 20 calls"), ("budget/limit_6.json", "at most 6 calls")):
        benchmark(DEV / file, experiment="Reduced budget", phase="development", question="Q10", approach=approach, changed="budget",
                  without=["C11"], limit=6 if "6" in approach else 20)


def evaluators():
    spec = importlib.util.spec_from_file_location("experiment", ROOT / "experiments" / "evaluators.py")
    experiment = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(experiment)
    names = {"answer_only": "answer only", "code_checks": "code checks", "judge": "AI judge", "code_checks_first": "code checks, before the fix"}
    arrived = dict(experiment.others())
    more = [{**r, "right": r["file"] not in experiment.OTHERS_WRONG, "code_checks": experiment.evaluators.code_checks(
        experiment.trace_of(r["file"], arrived[r["file"]], None))} for r in read(DEV / "evaluators" / "others.json")]
    for file, found, trial, which in (("verdicts_first_try", None, 1, "17 answers"), ("verdicts", None, 2, "17 answers"), ("others", more, 1, "138 more answers")):
        file = DEV / "evaluators" / f"{file}.json"
        found = found or read(file)
        for name in [n for n in names if n in found[0]]:
            for r in found:
                v, u = r[name], r[name].get("used", {})
                add("agrees with our label", v["right"] == r["right"], 1, experiment=f"Task 5, evaluators, {which}", phase="development", question="Q10",
                    approach=names[name], changed="evaluator", case=f"{r['file']}{' (planted mistake)' if r.get('planted') else ''}", trial=trial, max_model_calls=1,
                    input_tokens=u.get("input_tokens", 0), output_tokens=u.get("output_tokens", 0), model_calls=u.get("ai_calls", 0), tool_calls=0,
                    seconds=v.get("seconds"), cost=u.get("dollars", 0), trace=file, note=f"truth: {'right' if r['right'] else 'wrong'}")
            wrong, right = [r for r in found if not r["right"]], [r for r in found if r["right"]]
            same = dict(experiment=f"Task 5, evaluators, {which}", phase="development", question="Q10", approach=names[name], changed="evaluator", case="all together",
                        trial=trial, max_model_calls=1, trace=file)
            add("wrong work found (recall)", sum(not r[name]["right"] for r in wrong), len(wrong), **same)
            add("right work called wrong", sum(not r[name]["right"] for r in right), len(right), **same)


def search():
    labels = read(ROOT / "experiments" / "search_labels.json")
    for r in read(DEV / "search" / "orders_all_methods.json"):
        for top in (5, 10):
            add(f"right judgments in the top {top}", len(set(r["order"][:top]) & set(labels[r["topic"]])), len(labels[r["topic"]]), experiment="Search test",
                phase="development", question="Q6", approach=r["method"], changed="search", case=f"{r['topic']}, {r['style']} words", trial=1, model="bge-m3",
                max_model_calls=0, input_tokens=0, output_tokens=0, model_calls=0, tool_calls=1, seconds=round(r["seconds"], 3), cost=0,
                trace=DEV / "search" / "orders_all_methods.json")


def fixes():
    """Changes that we made or tried because of a failure."""
    for n in (1, 2):
        benchmark(DEV / "page" / f"after_fix_12_cases_{n}.json", experiment="Fix of the final answer, 12 cases", phase="development, after a fix", question="Q9",
                  approach="draft, reviewer, helpers", changed=f"last AI call sees the work log, version {n}")
    for file, approach in (("c11_before", "without the change"), ("c03_before", "without the change"), ("c11_after", "with the change (undone)"),
                           ("c03_after", "with the change (undone)"), ("12_cases_after", "with the change (undone)")):
        benchmark(DEV / "c11_fix" / f"{file}.json", experiment="Fix for C11, tried and undone", phase="after the final runs", question="Q9", approach=approach,
                  changed="tool descriptions and a reminder")


if __name__ == "__main__":
    for part in (final, early_benchmark, task1, task2, task3, task4, lessons, prompts, evaluators, search, fixes):
        part()
    with open(RESULTS / "results.csv", "w", newline="", encoding="utf-8") as f:
        table = csv.DictWriter(f, COLUMNS)
        table.writeheader()
        table.writerows(rows)
    print(f"{len(rows)} rows in results/results.csv")
