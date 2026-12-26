"""Learning from earlier work: after a conversation the AI may suggest one general lesson for later cases.

A lesson is about the way of working, never about a case. It is shown with every later question, also of other clients, so our
code refuses a lesson with names, numbers or copied sentences. Nothing is learned from a conversation with private notes.
The code cannot see whether the advice is good. So a lesson waits until a person says yes, like a reminder.
"""
import json
import re

from assistant.planner import record
from assistant.single_agent import MAX_AI_CALLS, call_ai

MOST_LESSONS = 5  # with more, people and the AI stop reading them

RULES = """You look back at one finished conversation of a law office's assistant, to help it work better in OTHER cases.
You get the assistant's rules, the question, what it did, its answer, the facts it saved in the notebook, and the lessons it has.
First compare the answer with the saved facts. Later, a colleague may have only the saved facts. List every important limit,
warning or open point that stands in the answer but in none of the saved facts. Then look for one of these:
- a mistake: something on that list would mislead the colleague, something important was missed, a tool refused something, or an answer had to be corrected;
- a success: a step that clearly prevented a mistake and is not obvious.
Most conversations teach nothing new. Then lesson is null. It is also null if a lesson it has already says the same.
A lesson is one short instruction that would help with a different client, a different kind of document and a different question.
It never goes against the assistant's rules. No names, numbers, dates or details of this case. Say what to do and when."""
TEXT = {"type": "string"}
LOOK_BACK = {"type": "json_schema", "name": "look_back", "strict": True, "schema": record(
    only_in_the_answer={"type": "array", "items": TEXT}, what_happened=TEXT, kind={"type": "string", "enum": ["mistake", "success", "nothing new"]},
    lesson={"type": ["string", "null"]})}


def worth_looking_back(run):
    """Decided by code, so a simple conversation costs nothing: something was saved, refused or sent back."""
    return bool(run["sent_back"]) or any(s["tool"] == "save_fact" or str(s["result"]).startswith(("Not ", "Tool error"))
                                         for s in run["steps"])


def problem_with(lesson, run):
    """Why a lesson may not be kept. None if it is general enough."""
    if re.search(r"\d|\bsc-|@", lesson):
        return "it contains a number or an ID"
    if names := re.findall(r"(?<=[\w,;:)] )[A-Z]\w+", lesson):
        return f"it contains names: {', '.join(names)}"
    words = re.findall(r"\w+", lesson.lower())
    case = " ".join(re.findall(r"\w+", json.dumps([run["question"], run["answer"], run["steps"]], ensure_ascii=False).lower()))
    if any(" ".join(words[i:i + 6]) in case for i in range(len(words) - 5)):
        return "it copies a sentence of the case"
    return None


def learn(client, memory, run, learned_from):
    """run: the saved record of one conversation (see ask in single_agent.py). Returns what was decided and why."""
    done = {"learned_from": learned_from, "suggested": False, "why_not": None, "answer": None,
            "used": {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}}
    if run["error"] or not worth_looking_back(run):
        return {**done, "why_not": "nothing was saved, refused or sent back"}
    if run["most_secret_seen"] == "lawyer_private":
        return {**done, "why_not": "private notes were shown in this conversation"}
    if len(memory.lessons()) >= MOST_LESSONS:
        return {**done, "why_not": "there are enough lessons. Remove one first"}
    message = {"the assistant's rules": run["rules"], "question": run["question"], "answer": run["answer"], "sent back": run["sent_back"],
               "did": [{"tool": s["tool"], "input": s["args"], "result": str(s["result"])[:300]} for s in run["steps"]],
               "facts saved": [s["args"] for s in run["steps"] if s["tool"] == "save_fact" and str(s["result"]).startswith("Saved")],
               "lessons it has already": [x["text"] for x in memory.lessons()]}
    reply = call_ai(client, done["used"], MAX_AI_CALLS, lambda: None, instructions=RULES,
                    input=[{"role": "user", "content": json.dumps(message, ensure_ascii=False)}], text={"format": LOOK_BACK})
    done["answer"] = answer = json.loads(reply.output_text)
    if answer["kind"] == "nothing new" or not answer["lesson"]:
        return {**done, "why_not": "the AI found nothing new to learn"}
    if problem := problem_with(answer["lesson"], run):
        return {**done, "why_not": problem}
    memory.save_lesson(answer["lesson"], answer["kind"], answer["what_happened"], learned_from)
    return {**done, "suggested": True}
