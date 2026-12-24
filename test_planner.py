"""Checks for the planner. The AI is played by simple functions, so no OpenAI key is needed."""
import json
import threading
from types import SimpleNamespace as Obj

import openai
import pytest

import planner
import single_agent
from test_benchmark import APPROVED, SEARCH, case, doc, final, play  # noqa: F401

TOOL = {"type": "function", "name": "look", "description": "d", "strict": True, "parameters": {}}


@pytest.fixture(autouse=True)
def own_spending_file(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


def step(id, *needs, task=None):
    return {"id": id, "task": task or f"do {id}", "needs": list(needs)}


class Office:
    """A pretend toolbox that notices if two tools ever run at the same time."""
    def __init__(self):
        self.opened, self.known_judgments, self.busy, self.clash = {}, set(), False, False

    def run(self, name, args):
        self.clash |= self.busy
        self.busy = True
        threading.Event().wait(0.02)
        self.busy = False
        return "ok"


def go(plan, work, check, max_calls=20, news=lambda: []):
    """Run the planner with a pretend AI. plan: list of steps. work(task, n) and check(message) give the replies."""
    events, used, tries, office = [], {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}, {}, Office()

    def create(**request):
        rules, message = request["instructions"], request["input"][0]["content"]
        usage = Obj(input_tokens=10, output_tokens=1)
        if "ONLY to make the plan" in rules:
            text = json.dumps({"steps": plan})
        elif "Do only this step: " in rules:
            task = rules.split("Do only this step: ")[1].split("\n")[0]
            tries[task] = tries.get(task, 0) + 1
            text = work(task, tries[task])
            if text == "tool" and request["tool_choice"] != "none":
                return Obj(output=[Obj(type="function_call", name="look", arguments="{}", call_id="c")], output_text="", usage=usage)
        elif "check the finished work" in rules:
            text = json.dumps(check(message))
        elif "write the final answer" in rules:
            text = json.dumps({"answer": "LAST"})
        else:
            text = "ALONE"
        return Obj(output=[], output_text=text, usage=usage)

    answer = planner.plan_and_act(Obj(responses=Obj(create=create)), office, used, [], "RULES", lambda: "GOAL", [TOOL],
                                  max_calls=max_calls, note=lambda e, **w: events.append((e, w)), news=news)
    return Obj(answer=answer, used=used, events=events, office=office,
               started=[w["step"] for e, w in events if e == "step_started"])


def done(message):
    return {"reason": "", "steps": [], "answer": "GOOD"}


def test_independent_steps_really_run_at_the_same_time():
    both_here = threading.Barrier(2, timeout=5)  # breaks unless two steps are working at the same moment

    def work(task, n):
        if n == 1:
            both_here.wait()
            return "tool"
        return "found it"
    r = go([step("a"), step("b")], work, done)
    assert r.answer == "GOOD" and not r.office.clash
    assert r.used["ai_calls"] == 6 and r.used["input_tokens"] == 60  # plan, 2 x 2, check: nothing lost in the counting


def test_a_dependent_step_waits_and_gets_the_report():
    seen = []

    def check(message):
        seen.append(message)
        return done(message)
    r = go([step("c", "a", "b"), step("a"), step("b")], lambda task, n: f"report of {task}", check)
    assert set(r.started[:2]) == {"a", "b"} and r.started[2:] == ["c"] and "report of do c" in seen[0]


def test_one_small_piece_of_work_gets_no_team():
    r = go([step("a")], None, None)
    assert r.answer == "ALONE" and r.used["ai_calls"] == 2


def test_with_very_few_calls_it_does_not_plan():
    r = go(None, None, None, max_calls=3)
    assert r.answer == "ALONE" and r.used["ai_calls"] == 1 and r.events[0][0] == "no_plan"


def test_a_failed_step_changes_the_plan():
    def work(task, n):
        if task == "do a":
            raise openai.APIError("broken", Obj(headers={}), body=None)
        return "fine"

    def check(message):
        return done(message) if "do other way" in message or '"x"' in message else {"reason": "a failed", "steps": [step("x")], "answer": None}
    r = go([step("a"), step("b"), step("c", "a")], work, check)
    assert r.answer == "GOOD" and sorted(r.started) == ["a", "b", "x"]  # c was replaced before it began
    assert [e for e, _ in r.events].count("plan_changed") == 1


def test_news_changes_the_plan_before_the_waiting_steps_begin():
    arrived = []

    def work(task, n):
        if task == "do a":
            arrived.append("new notice")
        return "fine"

    def check(message):
        return {"reason": "news", "steps": [step("new", "a")], "answer": None} if "new notice" in message else done(message)
    r = go([step("a"), step("b"), step("old", "a")], work, check, news=lambda: list(arrived))
    assert r.answer == "GOOD" and "old" not in r.started and r.started[-1] == "new"


def test_it_never_changes_the_plan_forever():
    count = iter(range(100))
    r = go([step("a"), step("b")], lambda t, n: "fine",
           lambda m: {"reason": "", "steps": [step(f"more{next(count)}")], "answer": None}, max_calls=40)
    assert r.answer == "LAST" and [e for e, _ in r.events].count("plan_changed") == planner.MAX_CHANGES


@pytest.mark.parametrize("limit", [5, 6, 7, 8, 11, 20])
def test_steps_that_never_stop_still_respect_the_limit(limit):
    r = go([step(x) for x in "abcde"], lambda t, n: "tool",
           lambda m: {"reason": "", "steps": [step("y"), step("z")], "answer": None}, max_calls=limit)
    assert r.used["ai_calls"] <= limit and r.answer == "LAST"


def test_a_plan_with_a_circle_or_unknown_steps_still_works():
    r = go([step("a", "b"), step("b", "a", "made-up")], lambda t, n: "fine", done)
    assert r.answer == "GOOD" and sorted(r.started) == ["a", "b"]


def test_after_a_real_crash_finished_steps_are_not_repeated(play):  # noqa: F811
    c = case([doc("n1", "Hearing 2030-01-05.")], [{"type": "write_failure", "tool": "apply_action", "mode": "commit_then_timeout_once"},
             {"type": "restart"}, {"type": "repeat_event", "action_id": "go"}], approvals=APPROVED)

    def text(t):  # a report of a step is plain text; the pretend server sends JSON, which is text too
        return {"report": t}
    apply = [("apply_action", {"approval_id": "ok1"})]
    r = play(c, {"steps": [step("read"), step("act", "read")]}, [SEARCH], text("read it"), apply,
             apply, text("was already done"), {"reason": "", "steps": [], "answer": final()}, system="proposed")
    assert r["state"]["calendar"] == {"go": "2030-01-05"} and r["policy_violations"] == 0
    assert [e["step"] for e in r["trace"] if e["event"] == "step_started"] == ["read", "act", "act"]
    assert [e for e in r["trace"] if e["event"] == "continued_after_restart"][0]["finished_steps"] == ["read"]
    assert r["usage"]["model_calls"] == 7


def test_the_fixed_plan_runs_in_order_and_never_changes(monkeypatch):
    real = planner.plan_and_act
    monkeypatch.setattr(planner, "plan_and_act", lambda *a, **k: real(*a, **k, fixed_plan=["one", "two", "three"]))
    r = go(None, lambda task, n: f"report of {task}", None)  # no plan and no check are asked from the AI
    assert r.started == ["step-1", "step-2", "step-3"] and r.answer == "LAST" and r.used["ai_calls"] == 4
