"""Task 1: three ways to organise the work, on requests of different size.

    python experiments/task1.py --folder results/development/task1 [--trials 1] [--only brief] [--systems single]

The checks below were written before the first run. They look for facts that we found in the documents ourselves.
"""
import argparse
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
from assistant.memory import Memory  # noqa: E402
from assistant.single_agent import ask  # noqa: E402
from assistant.tools import load_model  # noqa: E402

KALATHIA, BOGHARA = "sc-efbf193a24e75f12", "sc-ab2a746e4d3deaf9"
RESHMI, NORTEL = "sc-d49d61fc4803b680", "sc-abaf0e20b5b849c1"
MONEY = lambda n: n.replace(",", ",?")  # noqa: E731  "400,000" or "400000"

CASES = {
    "simple": {
        "who": "nisha", "question": "How much does Aster say is still unpaid, and when does Horizon say it paid?",
        "checks": {"400,000 unpaid": MONEY("400,000"), "28 March 2026": r"28 March 2026",
                   "names both sources": r"(?s)matter-a-petition.*matter-a-response|matter-a-response.*matter-a-petition"},
        "useful": {"list_client_documents", "read_client_document", "save_fact"},
        "needed": [{"read_client_document"}],
    },
    "unfamiliar": {  # no client document helps here: the saved analyses are the right place to look
        "who": "arjun", "question": "In R.L. Kalathia & Co v State of Gujarat, who wrote the judgment, was the appeal allowed, "
                                    "and which earlier cases did the court discuss about certificates?",
        "checks": {"author": r"Sathasivam", "allowed": r"(?i)\ballowed\b", "Reshmi": r"Reshmi", "Ambica": r"Ambica",
                   "Boghara": r"Boghara", "source": KALATHIA},
        "useful": {"search_judgments", "read_judgment", "read_analysis:metadata", "read_analysis:citations",
                   "read_analysis:conclusions", "read_analysis:ner", "read_analysis:rhetorical_roles", "save_fact"},
        "needed": [{"search_judgments"}, {"read_judgment", "read_analysis:metadata", "read_analysis:rhetorical_roles"},
                   {"read_judgment", "read_analysis:citations", "read_analysis:rhetorical_roles"}],
    },
    "new": {  # added later, for the reviewer version, and saved to git before its first run
        "who": "arjun", "question": "For another client: which judgments in our library deal with back wages for an employee, "
                                    "and what did the court finally order about them in each?",
        # Six judgments fit. Until 24 December the list had only the first three, and the old scores used that shorter list.
        "checks": {"Jai Dev Gupta": r"sc-b9f78b3e9a415367", "his result": r"May,? 1986",
                   "Gauri Shanker": r"sc-6e67584e2c0476ab", "his result (25%)": r"(?i)\b25\s?(?:%|per ?cent)",
                   "U.P. State Textile": r"sc-2844eb1ef658b157",
                   "its result (sent back)": r"(?i)remit|remand|sent back|sent it back|afresh|fresh consideration",
                   "A.L. Kalara": r"sc-2b81e6d39b3451b3", "his result (50%)": r"(?i)Kalara[^\n]{0,600}\b50\s?(?:%|per ?cent)",
                   "Zamil Ahmed": r"sc-fa4530cbd5f1c29a", "his result (full)": r"(?i)Zamil[^\n]{0,600}full back[- ]?wages",
                   "Vinod Kumar": r"sc-8e7a4911b7f0afcb",
                   "his result (removal stays)": r"(?i)Vinod Kumar[^\n]{0,600}(?:restor|upheld|uphold|no back[- ]?wages)"},
        "useful": {"search_judgments", "read_judgment", "save_fact", "read_analysis:conclusions", "read_analysis:rhetorical_roles",
                   "read_analysis:extractive_summaries", "read_analysis:abstractive_summaries", "read_analysis:metadata"},
        "needed": [{"search_judgments"}, {"read_judgment", "read_analysis:conclusions", "read_analysis:rhetorical_roles"}],
    },
    "brief": {  # the first request of the story
        "who": "nisha", "question": "Prepare this matter for review. Give me a numbered brief covering both accounts, useful "
                                    "authorities, what evidence is missing and the team's next steps.",
        "checks": {
            "numbered": r"(?m)^\W*1[.)]", "invoice 480,000": MONEY("480,000"), "received 80,000": MONEY(r"\b80,000"),
            "unpaid 400,000": MONEY("400,000"), "Horizon's date": r"28 March 2026", "Horizon's reference": r"TXN-CEDAR-17",
            "certificate date": r"29 March 2026", "certificate disputed": r"(?i)volunt|pressure|coerc",
            "bank record missing": r"(?i)bank", "date of the 80,000 missing":
                r"(?is)80,?000.{0,200}(?:\bdate|\bwhen\b)|(?:\bdate|\bwhen\b).{0,200}80,?000",
            "next steps": r"(?i)next step", "Kalathia": KALATHIA, "Boghara": BOGHARA,
            "third authority": f"{RESHMI}|{NORTEL}"},
        "useful": {"list_client_documents", "read_client_document", "search_judgments", "read_judgment", "save_fact",
                   "read_analysis:rhetorical_roles", "read_analysis:conclusions", "read_analysis:extractive_summaries",
                   "read_analysis:citations", "read_analysis:abstractive_summaries", "look_up_calendar"},
        "needed": [{"read_client_document"}, {"search_judgments"}, {"read_judgment", "read_analysis:rhetorical_roles"}],
    },
}


def score(case, run):
    """Everything is counted by code from the saved log. No AI judges here."""
    answer = run["answer"] or ""
    steps = [s for s in run["steps"] if s["tool"] != "look_up_facts"]  # the notebook is given, not chosen
    kinds = [s["tool"] + (f":{s['args'].get('analysis')}" if s["tool"] == "read_analysis" else "") for s in steps]
    calls = [json.dumps([s["tool"], s["args"]], sort_keys=True) for s in steps]
    missing = [name for name, pattern in case["checks"].items() if not re.search(pattern, answer)]
    begun = [e["step"] for e in run["events"] if e["event"] == "step_started"]
    return {
        "checks_passed": len(case["checks"]) - len(missing), "checks_total": len(case["checks"]), "missing": missing,
        "unread_citation_warning": "WARNING: cited" in answer, "error": run["error"],
        "useful_selections": sum(k in case["useful"] for k in kinds), "selections": len(kinds),
        "needed_found": sum(any(k in group for k in kinds) for group in case["needed"]), "needed": len(case["needed"]),
        "repeated_calls": len(calls) - len(set(calls)), "steps_done": len(begun),
        "reviews": sum(e["event"] == "review" for e in run["events"]),
        "gaps_found": sum(len(e["steps"]) for e in run["events"] if e["event"] == "review"),
        "ai_calls": run["used"]["ai_calls"], "tool_calls": len(steps), "input_tokens": run["used"]["input_tokens"],
        "output_tokens": run["used"]["output_tokens"], "dollars": round(run["used"]["dollars"], 6), "seconds": run["seconds"]}


def run_one(folder, name, system, trial):
    case, file = CASES[name], folder / f"{name}_{system}_{trial}.json"
    with tempfile.TemporaryDirectory() as clean:  # every run starts with an empty notebook
        try:
            ask(OpenAI(max_retries=0), load_people()[case["who"]], case["question"], Memory(Path(clean) / "case.db"),
                system=system, file=file)
        except Exception as e:  # a failed run is a result too: it is already in the file
            print(name, system, trial, "failed:", e)
    row = {"case": name, "system": system, "trial": trial, "file": file.name, **score(case, json.loads(file.read_text()))}
    print(json.dumps(row, ensure_ascii=False))
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--only", nargs="*", default=list(CASES))
    p.add_argument("--systems", nargs="*", default=["single", "fixed", "adaptive"])
    a = p.parse_args()
    a.folder.mkdir(parents=True, exist_ok=True)
    load_model().encode("warm up")  # loading the search model is not part of the measured time
    jobs = [(a.folder.resolve(), n, s, t) for t in range(1, a.trials + 1) for n in a.only for s in a.systems]
    with ThreadPoolExecutor(3) as pool:  # three runs at a time, the same for every system
        rows = list(pool.map(lambda j: run_one(*j), jobs))
    scores, new = a.folder / "scores.json", {r["file"] for r in rows}
    old = json.loads(scores.read_text()) if scores.exists() else []
    scores.write_text(json.dumps([r for r in old if r["file"] not in new] + rows, ensure_ascii=False, indent=1), encoding="utf-8")
