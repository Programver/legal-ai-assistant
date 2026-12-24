"""The second assistant: plan -> do the steps (independent ones at the same time) -> check -> answer or change the plan.

Every step is done by the simple loop of single_agent.py, with the same guarded tools.
LangGraph runs the flow and saves the position, so finished steps are not repeated after a restart.
"""
import json
import operator
import sqlite3
import threading
from typing import Annotated, TypedDict

import openai
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from single_agent import MAX_AI_CALLS, call_ai, cited_but_not_opened, think_and_act

MAX_STEPS = 5
MAX_CHANGES = 2  # how often the plan may change
MAX_STEP_CALLS = 8
TOO_SMALL_TO_PLAN = 5  # with fewer AI calls than this, planning costs more than it helps

# The fixed plan, for comparison: always the same four steps, one after the other, never changed.
FIXED_PLAN = ["Read the client documents and write down what each side claims, as far as the question needs it.",
              "Search the judgments for authorities that matter for the question.",
              "Open the most useful judgments and check what the court itself decided.",
              "Write down which evidence is missing, what is still open, and useful next steps."]

PLAN_JOB = """
Your job now is ONLY to make the plan. Do not answer yet.
- Write at most {steps} steps. Each step is done by a separate worker, who sees the goal, what is saved in the office,
  and the results of the steps named in `needs`. Steps that do not need each other run at the same time.
- Make a separate step only for a separate piece of work. Finding a document and using it belong to the same step.
- No steps for checking, summing up or writing the final answer: that happens anyway.
- If the goal is one small piece of work, one step is best.
The workers have these tools:
{tools}"""

STEP_JOB = """
You are the worker for ONE step of a plan. Do only this step: {task}
Others do the rest: {others}
For this step you have at most {calls} AI calls.
If you get NEWS about a new document, do not work on it. Finish your step and mention it: the plan will be changed.
End with a short report: what you found, with the IDs of the sources, what you saved, and what did not work."""

CHECK_JOB = """
Your job now is to check the finished work against the goal.
- If something needed is missing, a step failed, or news changes the result: write the steps still to be done.
  They replace all steps that are not finished. Use new step IDs. `needs` may name finished steps too.
  As few steps as possible: reading a new document and making all corrections it needs is ONE step.
- Otherwise leave steps empty and write the final answer, only from the reports and what is saved."""

LAST_JOB = """
Your job now is to write the final answer, only from the reports and what is saved. No more work is possible.
Say what is missing, if something is."""


def record(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string"}
STEPS = {"type": "array", "items": record(id=TEXT, task=TEXT, needs={"type": "array", "items": TEXT})}


class Position(TypedDict):
    """What LangGraph saves after every move."""
    steps: list                                      # the plan
    results: Annotated[dict, operator.or_]           # step ID -> report. Parallel steps each add their own
    changes: int
    news_seen: int
    answer: str


class OneAtATime:
    """Parallel steps share one office. Only one of them may use a tool at any moment."""

    def __init__(self, tools, lock, step=None):
        self.tools, self.lock, self.step = tools, lock, step

    def run(self, name, args):
        with self.lock:
            result = self.tools.run(name, args)
            if self.step and getattr(self.tools, "log", None):
                self.tools.log[-1]["step"] = self.step  # so the log shows who did what
            return result

    def __getattr__(self, name):
        return getattr(self.tools, name)


class Budget:
    """Divides the AI calls between the steps, so that together they never go over the limit."""

    def __init__(self, used, max_calls, after_call, lock):
        self.used, self.max, self.after_call, self.lock = used, max_calls, after_call, lock
        self.promised = {}  # step ID -> calls it may still make

    def left(self):
        return self.max - self.used["ai_calls"] - sum(self.promised.values())

    def take(self, step, unfinished):
        with self.lock:
            to_start = max(1, unfinished - len(self.promised))
            share = max(0, min(MAX_STEP_CALLS, (self.left() - 1) // to_start))  # one call is kept for the answer
            self.promised[step] = share
        mine = dict.fromkeys(self.used, 0)
        counted = dict(mine)

        def after_step_call():
            with self.lock:
                self.promised[step] = share - mine["ai_calls"]
                for k in mine:
                    self.used[k] += mine[k] - counted[k]
                    counted[k] = mine[k]
                self.after_call()
        return share, mine, after_step_call

    def give_back(self, step):
        with self.lock:
            self.promised.pop(step, None)


def failed(report):
    return report.startswith("STEP FAILED")


def tidy(steps, results):
    """The AI's plan, made safe: known IDs only, no finished step twice, not too many."""
    steps = [s for s in steps if s["id"] not in results][:MAX_STEPS]
    known = {s["id"] for s in steps} | set(results)
    return [{**s, "needs": [n for n in s["needs"] if n in known and n != s["id"]]} for s in steps]


def plan_and_act(client, tools, used, sent_back, rules, context, tool_list, max_calls=MAX_AI_CALLS, answer_format=None,
                 after_call=lambda: None, note=lambda event, **what: None, news=lambda: [], save_file=None, name="goal",
                 fixed_plan=None):
    """Does the same job as think_and_act. `context` is a function that gives the goal and the saved state of now."""
    lock = threading.RLock()
    tools = OneAtATime(tools, lock)
    budget = Budget(used, max_calls, after_call, lock)
    answer_schema = answer_format["schema"] if answer_format else TEXT

    def tell(event, **what):
        with lock:
            note(event, **what)

    def now():
        with lock:
            return context()

    def ask_for(schema, job, message):
        """One AI call without tools, that must answer in the given form."""
        with lock:  # no step is running now
            reply = call_ai(client, used, max_calls, after_call, instructions=rules + "\n" + job,
                            input=[{"role": "user", "content": message}],
                            text={"format": {"type": "json_schema", "name": "form", "strict": True, "schema": schema}})
        return json.loads(reply.output_text)

    def alone():
        return think_and_act(client, tools, used, sent_back, rules, now(), tool_list=tool_list, max_calls=max_calls,
                             answer_format=answer_format, after_call=after_call)

    # ---- the boxes ----

    def plan(position):
        if fixed_plan:
            steps = [{"id": f"step-{i}", "task": t, "needs": [f"step-{n}" for n in range(1, i)]}
                     for i, t in enumerate(fixed_plan, 1)]
            tell("plan", steps=steps)
            return {"steps": steps, "results": {}, "changes": MAX_CHANGES, "news_seen": len(news()), "answer": ""}
        job = PLAN_JOB.format(steps=MAX_STEPS, tools="\n".join(f"  {t['name']}: {t['description']}" for t in tool_list))
        steps = tidy(ask_for(record(steps=STEPS), job, now())["steps"], {})
        tell("plan", steps=steps)
        return {"steps": steps, "results": {}, "changes": 0, "news_seen": len(news()), "answer": ""}

    def do_alone(position):
        return {"answer": alone()}

    def do_step(job):
        step, results = job["step"], job["results"]
        share, mine, after_step_call = budget.take(step["id"], job["unfinished"])
        tell("step_started", step=step["id"], task=step["task"], needs=step["needs"], ai_calls_allowed=share)
        try:
            if share < 2:
                report = "STEP FAILED: no AI calls were left for it."
            else:
                needed = {n: results[n] for n in step["needs"] if n in results}
                message = now() + (f"\n\nReports of earlier steps:\n{json.dumps(needed, ensure_ascii=False)}" if needed else "")
                back = []
                report = think_and_act(client, OneAtATime(tools.tools, lock, step["id"]), mine, back, rules + "\n" + STEP_JOB.format(
                    task=step["task"], others=job["others"] or "nobody", calls=share), message,
                    tool_list=tool_list, max_calls=share, after_call=after_step_call)
                sent_back.extend(back)
        except openai.APIError as e:
            report = f"STEP FAILED: {type(e).__name__}"
        finally:
            budget.give_back(step["id"])
        tell("step_finished", step=step["id"], report=report)
        return {"results": {step["id"]: report}}

    def look_again(position):
        """Parallel steps meet here before the next move."""
        return {}

    def check(position):
        done = {s: r for s, r in position["results"].items()}
        waiting = [s for s in position["steps"] if s["id"] not in done]
        latest_news = news()
        message = (f"{now()}\n\nReports of the finished steps:\n{json.dumps(done, ensure_ascii=False)}\n\n"
                   f"Steps not finished: {json.dumps(waiting, ensure_ascii=False)}\n"
                   f"News since the plan was made: {json.dumps(latest_news[position['news_seen']:], ensure_ascii=False)}")
        may_change = position["changes"] < MAX_CHANGES and budget.left() >= 4  # a new step (2), the check, and this call
        if may_change:
            form = record(reason=TEXT, steps=STEPS, answer={"anyOf": [answer_schema, {"type": "null"}]})
            reply = ask_for(form, CHECK_JOB, message)
            new = tidy(reply["steps"], done)
            if new:
                tell("plan_changed", reason=reply["reason"], steps=new)
                finished = [s for s in position["steps"] if s["id"] in done and not failed(done[s["id"]])]
                return {"steps": finished + new, "changes": position["changes"] + 1, "news_seen": len(latest_news)}
            answer = reply["answer"]
        if not may_change or answer is None:
            if used["ai_calls"] >= max_calls:
                raise RuntimeError("No AI calls are left to write the answer.")
            answer = ask_for(record(answer=answer_schema), LAST_JOB, message)["answer"]
        answer = json.dumps(answer, ensure_ascii=False) if answer_format else answer
        unread = cited_but_not_opened(answer, tools)
        if unread and not answer_format:
            answer += f"\n\nWARNING: cited without being opened, so do not rely on: {', '.join(unread)}"
        return {"answer": answer, "news_seen": len(latest_news)}

    # ---- the arrows ----

    def next_move(position):
        done = position["results"]
        waiting = [s for s in position["steps"] if s["id"] not in done]
        if not done and len(waiting) <= 1:
            return "do_alone"  # one piece of work needs no team
        trouble = any(failed(done.get(s["id"], "")) for s in position["steps"]) or len(news()) > position["news_seen"]
        if not waiting or (trouble and done) or budget.left() < 3:
            return "check"
        ready = [s for s in waiting if all(n in done for n in s["needs"])] or waiting  # needs in a circle: do them all
        return [Send("do_step", {"step": s, "results": done, "unfinished": len(waiting),
                                 "others": "; ".join(o["task"] for o in waiting if o is not s)}) for s in ready]

    def after_check(position):
        return END if position["answer"] else next_move(position)

    if not fixed_plan and max_calls - used["ai_calls"] < TOO_SMALL_TO_PLAN:
        tell("no_plan", reason="Too few AI calls are left for planning.")
        return alone()

    flow = StateGraph(Position)
    for box in (plan, do_alone, do_step, look_again, check):
        flow.add_node(box.__name__, box)
    flow.add_edge(START, "plan")
    flow.add_conditional_edges("plan", next_move, ["do_alone", "do_step", "check"])
    flow.add_edge("do_step", "look_again")
    flow.add_conditional_edges("look_again", next_move, ["do_step", "check"])
    flow.add_conditional_edges("check", after_check, ["do_step", "check", END])
    flow.add_edge("do_alone", END)

    saver = SqliteSaver(sqlite3.connect(save_file, check_same_thread=False)) if save_file else None
    graph = flow.compile(checkpointer=saver)
    if not saver:
        return graph.invoke({"changes": 0}, {"recursion_limit": 60})["answer"]
    # A finished run stays as it is. An interrupted one continues where it stopped.
    number = 1
    while True:
        settings = {"configurable": {"thread_id": f"{name}-{number}"}, "recursion_limit": 60}
        saved = graph.get_state(settings)
        if not saved.values and not saved.next:
            return graph.invoke({"changes": 0}, settings, durability="sync")["answer"]
        if saved.next:
            tell("continued_after_restart", finished_steps=list(saved.values.get("results", {})))
            return graph.invoke(None, settings, durability="sync")["answer"]
        number += 1
