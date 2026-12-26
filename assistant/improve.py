"""Improves the rules (the system prompt) of the benchmark automatically: find the cause, suggest ONE change, test it, keep or undo it.

The AI only suggests. The code below tests and decides. The AI sees its own work log and the names of the failed checks,
never the right answers.
"""
import json
import re

from assistant.planner import record
from assistant.single_agent import call_ai

ROUNDS = 3        # at most so many suggestions
LONGEST = 600     # characters of a new rule
CAUSES = ["planning", "memory", "context", "prompt", "tools", "reasoning", "too few AI calls"]
TEXT = {"type": "string"}
FORM = {"type": "json_schema", "name": "suggestion", "strict": True, "schema": record(
    cause={"type": "string", "enum": CAUSES}, evidence=TEXT, can_rules_fix_it={"type": "boolean"}, old_text=TEXT, new_text=TEXT, why=TEXT)}

JOB = """You improve the rules of an assistant in a law office. You get its rules, its failed runs (goal, every step, answer, and the names of
the failed checks), and changes that were already tried.
1. Find the cause. Compare what the goal needs with every step in the log. In `evidence` name the step that is wrong or missing.
   If a rule for it already exists, ask yourself why it was not followed.
2. Can a change of the rules fix it? A broken tool or a lost saved fact needs new code, not new rules.
3. If yes, suggest ONE small change. old_text is copied exactly from the rules and stands there only once. new_text takes its place. To add
   a rule, repeat old_text at the start of new_text. If no, leave both empty.
The change must help with ALL work of this kind: no names, dates, numbers or document IDs from these runs. Other tasks use the same rules
and must still work, so do not make the assistant do things that a goal does not ask for. Do not suggest again what was tried."""


def suggest(client, rules, failures, tried, used):
    reply = call_ai(client, used, 99, lambda: None, instructions=JOB, text={"format": FORM}, input=[{"role": "user", "content": json.dumps(
        {"rules": rules, "failed runs": failures, "already tried": tried}, ensure_ascii=False)}])
    return json.loads(reply.output_text)


def problem_with(rules, s):
    """Why a suggestion may not even be tested. None means: it may."""
    if not s["can_rules_fix_it"]:
        return "the cause cannot be fixed with rules"
    if not s["old_text"] or rules.count(s["old_text"]) != 1:
        return "old_text does not stand exactly once in the rules"
    if s["old_text"] == s["new_text"]:
        return "it changes nothing"
    if len(s["new_text"]) - len(s["old_text"]) > LONGEST:
        return "the new rule is too long"
    if rules.replace(s["old_text"], s["new_text"]).count("{calls}") != rules.count("{calls}"):
        return "it breaks the place for the number of AI calls"
    if new := set(re.findall(r"\b\w*\d\w*\b", s["new_text"])) - set(re.findall(r"\b\w*\d\w*\b", rules)):
        return f"it contains details of one case: {sorted(new)}"


def passes(results):
    """results: {case: [True, False, ...]}"""
    return sum(sum(r) for r in results.values())


def decide(before, after):
    """Keep a change only if more runs pass in total and no case lost more than one run. (One run may be chance.)"""
    worse = [c for c in before if sum(after[c]) < sum(before[c]) - 1]
    if worse:
        return False, f"undone: {', '.join(worse)} got worse"
    if passes(after) <= passes(before):
        return False, f"undone: not better ({passes(before)} -> {passes(after)} runs passed)"
    return True, f"kept: {passes(before)} -> {passes(after)} runs passed"


def improve(client, rules, test, used, rounds=ROUNDS):
    """test(rules, name) runs the practice cases and returns (results, failures). Returns the best rules and the whole history."""
    results, failures = test(rules, "start")
    history = []
    for n in range(1, rounds + 1):
        if not failures:
            break
        tried = [{k: h[k] for k in ("old_text", "new_text", "decision")} for h in history]
        s = suggest(client, rules, failures, tried, used)
        if why_not := problem_with(rules, s):
            history.append({**s, "decision": f"not tested: {why_not}", "kept": False, "results": None})
            continue
        candidate = rules.replace(s["old_text"], s["new_text"])
        new_results, new_failures = test(candidate, f"suggestion_{n}")
        kept, decision = decide(results, new_results)
        history.append({**s, "decision": decision, "kept": kept, "results": new_results})
        if kept:
            rules, results, failures = candidate, new_results, new_failures  # otherwise the old rules simply stay
    return rules, history
