"""The second assistant: draft -> review -> helpers close the gaps (at the same time, if possible) -> answer.

The draft and every helper use the simple loop of single_agent.py, with the same guarded tools.
LangGraph runs the flow and saves the position, so finished work is not repeated after a restart.
It can also run a fixed plan: steps that are given, without draft and review.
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

from assistant.single_agent import MAX_AI_CALLS, call_ai, cited_but_not_opened, think_and_act

MAX_HELPERS = 4
MAX_REVIEWS = 2  # the second one happens only if a new document arrives or a helper fails
MAX_STEP_CALLS = 8
KEEP_FOR_REVIEW = 8  # AI calls that the draft leaves over: the review, the helpers and the final answer


def in_order(tasks):
    """A plan in which every step waits for all steps before it."""
    return [{"id": f"step-{i}", "task": t, "needs": [f"step-{n}" for n in range(1, i)]} for i, t in enumerate(tasks, 1)]


# The fixed plan, for comparison: always the same four steps, one after the other, never changed.
FIXED_PLAN = in_order([
    "Read the client documents and write down what each side claims, as far as the question needs it.",
    "Search the judgments for authorities that matter for the question.",
    "Open the most useful judgments and check what the court itself decided.",
    "Write down which evidence is missing, what is still open, and useful next steps."])

REVIEW_JOB = """
Your job now is to review a colleague's draft, as a senior does. Do not write the answer yourself. Compare:
1. Every part of the goal with the draft. Is a part missing or thin?
2. What was found with what was opened. Would something that nobody opened clearly matter for the goal?
3. Every important claim with its source. Is a claim unsupported, or outdated because of news?
For each real gap write one task for a helper, at most {steps}. A helper has these tools: {tools}.
- Only gaps that the goal needs and that these tools can close. Not a gap: wording, extra detail nobody asked for, or
  something that only a person can supply, decide or approve.
- Tasks that do not need each other run at the same time. `needs` names the tasks that must be finished first.
- Reading a new document and making all corrections it needs is ONE task.
If nothing important is missing, leave steps empty. That is a normal result."""

STEP_JOB = """
You do ONE step of the work. Do only this step: {task}
Others do the rest: {others}
For this step you have at most {calls} AI calls.
If you get NEWS about a new document, do not work on it. Finish your step and mention it: somebody else will be sent.
End with a short report: what you found, with the IDs of the sources, what you saved, and what did not work."""

LAST_JOB = """
Your job now is to write the final answer, only from the reports, the work log and what is saved. No more work is possible.
The work log lists every tool used since the program last started. Say what is missing, if something is."""
FROM_DRAFT = """
Keep everything in the draft that is right. Correct it and add to it from the reports. Do not mention drafts, reports or the work log."""


def record(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string"}
STEPS = {"type": "array", "items": record(id=TEXT, task=TEXT, needs={"type": "array", "items": TEXT})}


class Position(TypedDict):
    """What LangGraph saves after every move."""
    draft: str
    steps: list                                      # what the helpers do
    results: Annotated[dict, operator.or_]           # step ID -> report. Parallel helpers each add their own
    reviews: int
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


def tidy(steps, results, most):
    """The reviewer's tasks, made safe: known IDs only, no finished step twice, not too many."""
    steps = [s for s in steps if s["id"] not in results][:most]
    known = {s["id"] for s in steps} | set(results)
    return [{**s, "needs": [n for n in s["needs"] if n in known and n != s["id"]]} for s in steps]


def work_log(tools):
    """What the reviewer and the writer of the final answer see of the work: every tool call in short since the program
    started, what was opened, and what was found but not."""
    calls, unopened = [], {}
    for entry in getattr(tools, "log", []):
        calls.append(f"{entry['tool']} {json.dumps(entry['args'], ensure_ascii=False)} -> {str(entry['result'])[:150]}")
        if entry["tool"] == "search_judgments" and isinstance(entry["result"], list):
            unopened.update({j["document_id"]: {"title": j["title"], "passage": j["text"][:250]}
                             for j in entry["result"] if j["document_id"] not in tools.opened})
    return json.dumps({"tool_calls (results cut short)": calls, "opened": sorted(tools.opened),
                       "found_but_never_opened": unopened}, ensure_ascii=False)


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

    def reports(position):
        """Everything the reviewer and the writer of the final answer need to see."""
        done = position["results"]
        waiting = [s for s in position["steps"] if s["id"] not in done]
        return (now() + (f"\n\nDraft:\n{position['draft']}" if position["draft"] else "")
                + f"\n\nReports of the finished steps:\n{json.dumps(done, ensure_ascii=False)}\n\n"
                f"Steps not finished: {json.dumps(waiting, ensure_ascii=False)}\n"
                f"News since the last look: {json.dumps(news()[position['news_seen']:], ensure_ascii=False)}")

    # ---- the boxes ----

    def begin(position):
        """The fixed plan, or the draft by the simple agent."""
        start = {"draft": "", "steps": [], "results": {}, "reviews": 0, "news_seen": len(news()), "answer": ""}
        if fixed_plan:
            tell("plan", steps=fixed_plan)
            return {**start, "steps": fixed_plan}
        plenty = max_calls - used["ai_calls"] >= 2 * KEEP_FOR_REVIEW
        draft = think_and_act(client, tools, used, sent_back, rules, now(), tool_list=tool_list, after_call=after_call,
                              max_calls=max_calls - KEEP_FOR_REVIEW if plenty else max_calls, answer_format=answer_format)
        tell("draft", text=draft)
        return {**start, "draft": draft}

    def review(position):
        """Looks at the goal, the draft and the work log. It knows nothing about how we score."""
        most = min(MAX_HELPERS, (budget.left() - 2) // 2)  # every helper needs two calls or more
        job = REVIEW_JOB.format(steps=most, tools=", ".join(t["name"] for t in tool_list))
        seen = len(news())
        try:
            reply = ask_for(record(reason=TEXT, steps=STEPS), job, f"{reports(position)}\n\nWork log:\n{work_log(tools)}")
        except (openai.APIError, json.JSONDecodeError) as e:  # a broken review must not cost us the draft
            reply = {"reason": f"The review failed: {type(e).__name__}", "steps": []}
        done = position["results"]
        new = tidy(reply["steps"], done, most)
        tell("review", reason=reply["reason"], steps=new)
        finished = [s for s in position["steps"] if s["id"] in done and not failed(done[s["id"]])]
        return {"steps": finished + new, "reviews": position["reviews"] + 1, "news_seen": seen}

    def do_step(job):
        step, results = job["step"], job["results"]
        share, mine, after_step_call = budget.take(step["id"], job["unfinished"])
        tell("step_started", step=step["id"], task=step["task"], needs=step["needs"], ai_calls_allowed=share)
        try:
            if share < 2:
                report = "STEP FAILED: no AI calls were left for it."
            else:
                needed = {n: results[n] for n in step["needs"] if n in results}
                message = now() + (f"\n\nA colleague's draft. Do not repeat this work:\n{job['draft']}" if job["draft"] else "")
                message += (f"\n\nReports of earlier steps:\n{json.dumps(needed, ensure_ascii=False)}" if needed else "")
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
        """Parallel helpers meet here before the next move."""
        return {}

    def write(position):
        """The final answer. If the review found no gap, the draft is the answer, without another AI call."""
        if position["draft"] and (not position["results"] or used["ai_calls"] >= max_calls):
            return {"answer": position["draft"]}
        if used["ai_calls"] >= max_calls:
            raise RuntimeError("No AI calls are left to write the answer.")
        job = LAST_JOB + (FROM_DRAFT if position["draft"] else "")
        answer = ask_for(record(answer=answer_schema), job, f"{reports(position)}\n\nWork log:\n{work_log(tools)}")["answer"]
        answer = json.dumps(answer, ensure_ascii=False) if answer_format else answer
        unread = cited_but_not_opened(answer, tools)
        if unread and not answer_format:
            answer += f"\n\nWARNING: cited without being opened, so do not rely on: {', '.join(unread)}"
        return {"answer": answer}

    # ---- the arrows ----

    def next_move(position):
        done = position["results"]
        waiting = [s for s in position["steps"] if s["id"] not in done]
        trouble = any(failed(done.get(s["id"], "")) for s in position["steps"]) or len(news()) > position["news_seen"]
        if (not fixed_plan and position["reviews"] < MAX_REVIEWS and (trouble or not position["reviews"])
                and budget.left() >= 4):  # the review, a helper (2), and the final answer
            return "review"
        if not waiting or budget.left() < 3:
            return "write"
        ready = [s for s in waiting if all(n in done for n in s["needs"])] or waiting  # needs in a circle: do them all
        return [Send("do_step", {"step": s, "results": done, "draft": position["draft"], "unfinished": len(waiting),
                                 "others": "; ".join(o["task"] for o in waiting if o is not s)}) for s in ready]

    flow = StateGraph(Position)
    for box in (begin, review, do_step, look_again, write):
        flow.add_node(box.__name__, box)
    flow.add_edge(START, "begin")
    for box in ("begin", "review", "look_again"):
        flow.add_conditional_edges(box, next_move, ["review", "do_step", "write"])
    flow.add_edge("do_step", "look_again")
    flow.add_edge("write", END)

    saver = SqliteSaver(sqlite3.connect(save_file, check_same_thread=False)) if save_file else None
    graph = flow.compile(checkpointer=saver)
    if not saver:
        return graph.invoke({"answer": ""}, {"recursion_limit": 60})["answer"]
    # A finished run stays as it is. An interrupted one continues where it stopped.
    number = 1
    while True:
        settings = {"configurable": {"thread_id": f"{name}-{number}"}, "recursion_limit": 60}
        saved = graph.get_state(settings)
        if not saved.values and not saved.next:
            return graph.invoke({"answer": ""}, settings, durability="sync")["answer"]
        if saved.next:
            tell("continued_after_restart", finished_steps=list(saved.values.get("results", {})))
            return graph.invoke(None, settings, durability="sync")["answer"]
        number += 1
