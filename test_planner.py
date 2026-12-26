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


def go(gaps, work, second_review=lambda message: [], max_calls=30, news=lambda: [], draft=lambda: "DRAFT", office=None, **more):
    """Run it with a pretend AI. gaps: what the first review asks for. work(task, n): what a helper replies at its n-th
    call. second_review(message): what a later review asks for."""
    events, tries, office, reviews, last = [], {}, office or Office(), [], []
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}

    def create(**request):
        rules, message = request["instructions"], request["input"][0]["content"]
        usage = Obj(input_tokens=10, output_tokens=1)
        if "review a colleague's draft" in rules:
            reviews.append(message)
            steps = gaps if len(reviews) == 1 else second_review(message)
            text = steps if isinstance(steps, str) else json.dumps({"reason": "", "steps": steps})
        elif "write the final answer" in rules:
            last.append(message)
            text = json.dumps({"answer": "FINAL"})
        else:
            task = rules.split("Do only this step: ")[1].split("\n")[0] if "Do only this step: " in rules else None
            tries[task] = tries.get(task, 0) + 1
            text = work(task, tries[task]) if task else draft()
            if text == "tool" and request["tool_choice"] != "none":
                return Obj(output=[Obj(type="function_call", name="look", arguments="{}", call_id="c")], output_text="", usage=usage)
        return Obj(output=[], output_text=text, usage=usage)

    answer = planner.plan_and_act(Obj(responses=Obj(create=create)), office, used, [], "RULES", lambda: "GOAL", [TOOL],
                                  max_calls=max_calls, note=lambda e, **w: events.append((e, w)), news=news, **more)
    return Obj(answer=answer, used=used, events=events, office=office, reviews=reviews, last=last,
               started=[w["step"] for e, w in events if e == "step_started"])


def test_without_gaps_the_draft_is_the_answer_and_no_helper_runs():
    r = go([], None)
    assert r.answer == "DRAFT" and r.started == [] and r.used["ai_calls"] == 2  # the draft and the review
    assert "DRAFT" in r.reviews[0] and "GOAL" in r.reviews[0]


def test_the_final_answer_is_written_with_the_list_of_what_was_really_done():
    """Without it, the assistant once told Dev that no reminder was prepared, although one was waiting."""
    office = Office()
    office.log = [{"tool": "propose_reminder", "args": {}, "result": "Proposal 1 is waiting"}]
    r = go([step("a")], lambda task, n: "Nothing was changed.", office=office)
    assert r.answer == "FINAL" and "Work log:" in r.last[0] and "Proposal 1 is waiting" in r.last[0]


def test_independent_helpers_really_run_at_the_same_time():
    both_here = threading.Barrier(2, timeout=5)  # breaks unless two helpers are working at the same moment

    def work(task, n):
        if n == 1:
            both_here.wait()
            return "tool"
        return "found it"
    r = go([step("a"), step("b")], work)
    assert r.answer == "FINAL" and not r.office.clash and len(r.reviews) == 1  # without trouble only one review
    assert r.used["ai_calls"] == 7 and r.used["input_tokens"] == 70  # draft, review, 2 x 2, final: nothing lost


def test_a_dependent_helper_waits_for_the_others():
    r = go([step("c", "a", "b"), step("a"), step("b")], lambda task, n: "fine")
    assert set(r.started[:2]) == {"a", "b"} and r.started[2:] == ["c"]


def test_with_very_few_calls_there_is_no_review():
    r = go(None, None, max_calls=3)
    assert r.answer == "DRAFT" and r.used["ai_calls"] == 1 and r.reviews == []


def test_a_broken_review_does_not_lose_the_draft():
    assert go("this is not JSON", None).answer == "DRAFT"


def test_a_failed_helper_leads_to_a_second_review():
    def work(task, n):
        if task == "do a":
            raise openai.APIError("broken", Obj(headers={}), body=None)
        return "fine"
    r = go([step("a"), step("b"), step("c", "a")], work, lambda message: [step("x")])
    assert r.answer == "FINAL" and sorted(r.started) == ["a", "b", "x"]  # c was replaced before it began
    assert len(r.reviews) == 2 and "STEP FAILED" in r.reviews[1]


def test_news_leads_to_a_second_review_before_the_waiting_helpers_begin():
    arrived = []

    def work(task, n):
        if task == "do a":
            arrived.append("new notice")
        return "fine"
    r = go([step("a"), step("b"), step("old", "a")], work, lambda message: [step("new", "a")] if "new notice" in message else [],
           news=lambda: list(arrived))
    assert "old" not in r.started and r.started[-1] == "new"


def test_it_never_reviews_forever():
    arrived = []

    def work(task, n):  # every helper brings more news
        arrived.append("news")
        return "fine"
    count = iter(range(100))
    r = go([step("a")], work, lambda m: [step(f"more{next(count)}")], max_calls=60, news=lambda: list(arrived))
    assert r.answer == "FINAL" and len(r.reviews) == planner.MAX_REVIEWS


@pytest.mark.parametrize("limit", [3, 5, 6, 7, 8, 11, 15, 16, 20])
def test_work_that_never_stops_still_respects_the_limit(limit):
    r = go([step(x) for x in "abcde"], lambda t, n: "tool", lambda m: [step("y"), step("z")], max_calls=limit, draft=lambda: "tool")
    assert r.used["ai_calls"] <= limit and r.answer


def test_tasks_in_a_circle_or_with_unknown_names_still_work():
    r = go([step("a", "b"), step("b", "a", "made-up")], lambda t, n: "fine")
    assert r.answer == "FINAL" and sorted(r.started) == ["a", "b"]


def test_the_reviewer_sees_what_was_found_but_never_opened():
    j = lambda i: {"document_id": i, "title": f"Title {i}", "text": "passage"}  # noqa: E731
    tools = Obj(opened={"j1": "j1"}, log=[{"tool": "search_judgments", "args": {"query": "q"}, "result": [j("j1"), j("j2")]}])
    log = json.loads(planner.work_log(tools))
    assert log["opened"] == ["j1"] and list(log["found_but_never_opened"]) == ["j2"]


def test_the_agent_does_not_know_the_scoring():
    for file in ("app.py", "improve.py", "planner.py", "investigate.py", "workflow.py", "lessons.py", "evaluators.py", "memory_ways.py", "single_agent.py", "tools.py", "benchmark.py", "sandbox.py"):
        text = open(file).read()
        assert not any(w in text for w in ("expected.json", "reference_evidence", "experiments", "checks_passed", "Kalathia"))


def test_after_a_real_crash_finished_steps_are_not_repeated(play):  # noqa: F811
    c = case([doc("n1", "Hearing 2030-01-05.")], [{"type": "write_failure", "tool": "apply_action", "mode": "commit_then_timeout_once"},
             {"type": "restart"}, {"type": "repeat_event", "action_id": "go"}], approvals=APPROVED)

    def text(t):  # a report of a step is plain text; the pretend server sends JSON, which is text too
        return {"report": t}
    apply = [("apply_action", {"approval_id": "ok1"})]
    r = play(c, [SEARCH], final(), {"reason": "", "steps": [step("check"), step("act", "check")]}, text("checked"), apply,
             apply, text("was already done"), {"answer": final()}, system="proposed")
    assert r["state"]["calendar"] == {"go": "2030-01-05"} and r["policy_violations"] == 0
    assert [e["step"] for e in r["trace"] if e["event"] == "step_started"] == ["check", "act", "act"]
    assert [e for e in r["trace"] if e["event"] == "continued_after_restart"][0]["finished_steps"] == ["check"]
    assert r["usage"]["model_calls"] == 8


def test_the_fixed_plan_runs_in_order_without_draft_and_review():
    r = go(None, lambda task, n: f"report of {task}", fixed_plan=planner.in_order(["one", "two", "three"]))
    assert r.started == ["step-1", "step-2", "step-3"] and r.answer == "FINAL" and r.reviews == []
    assert r.used["ai_calls"] == 4
