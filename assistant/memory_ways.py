"""Three simpler memories, only for the comparison with our notebook (memory.py). All four live in the same office file.

    recent    the last two conversations, word for word
    summary   one short text, written again by an AI after every conversation
    search    all conversations are kept. The three closest in meaning to the question are shown
    notebook  ours: single facts with their source and version, corrected and forgotten one by one

Every conversation keeps a secrecy level, and nobody is shown one that they may not read.
"""
import json
import re

import numpy as np

from assistant import tools as office_tools
from assistant.guard import may_read
from assistant.memory import strictest
from assistant.single_agent import MAX_AI_CALLS, ask, call_ai
from assistant.tools import TOOL_LIST, Tools

TABLES = """
CREATE TABLE IF NOT EXISTS conversations(number INTEGER PRIMARY KEY, matter TEXT, visibility TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS summaries(matter TEXT, visibility TEXT, text TEXT, PRIMARY KEY(matter, visibility));
"""
RECENT, CLOSEST, WORDS = 2, 3, 150

RULES = """
- IN THIS OFFICE the notebook is made automatically from earlier conversations. You cannot save, correct or forget anything
  yourself, so skip the rules about that. Its text can be outdated: nothing marks it."""

SUMMARY_RULES = f"""You keep the memory of a law office as one short text, at most {WORDS} words. You get the old text and a new
conversation. Write the text again so that it helps with later questions: facts with their source, who claims what, dates,
promises and wishes. Leave out what somebody asked to forget, and what will not matter later. Give only the new text."""

TOOLS_WITHOUT_NOTEBOOK = [t for t in TOOL_LIST if t["name"] not in ("save_fact", "forget_fact")]


def what_is_remembered(way, tools, question):
    """The text that the AI gets before the question."""
    db = tools.memory.db
    table = "summaries" if way == "summary" else "conversations"
    rows = [dict(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY rowid") if may_read(tools.person, dict(r))]
    if way == "recent":
        rows = rows[-RECENT:]
    if way == "search" and rows:
        model = office_tools.load_model()
        scores = model.encode([r["text"] for r in rows], normalize_embeddings=True) @ model.encode(question, normalize_embeddings=True)
        rows = [rows[i] for i in sorted(np.argsort(-scores)[:CLOSEST])]  # the closest ones, oldest first
    for r in rows:
        tools.saw(r)
    text = "\n---\n".join(r["text"] for r in rows) or "Nothing yet."
    tools.known_judgments |= set(re.findall(r"sc-\w+", text))
    return text


def remember(client, way, tools, question, answer, used):
    """After a conversation. Whatever was shown in it decides how secret it is."""
    db, person = tools.memory.db, tools.person
    level = strictest([tools.most_secret_seen] + (["team_internal"] if "team_internal" in person["allowed_visibility"] else []))
    text = f"{person['name']} asked: {question}\nAnswer: {answer}"
    if way != "summary":
        with db:
            db.execute("INSERT INTO conversations(matter, visibility, text) VALUES(?,?,?)", (person["matter"], level, text))
        return
    old = db.execute("SELECT text FROM summaries WHERE matter=? AND visibility=?", (person["matter"], level)).fetchone()
    reply = call_ai(client, used, MAX_AI_CALLS, lambda: None, instructions=SUMMARY_RULES, input=[{
        "role": "user", "content": json.dumps({"old text": old["text"] if old else "", "new conversation": text}, ensure_ascii=False)}])
    with db:  # one text for each secrecy level, so a private talk never gets into the team's text
        db.execute("INSERT OR REPLACE INTO summaries VALUES(?,?,?)", (person["matter"], level, reply.output_text))


def ask_with(way, client, person, question, memory, file):
    """One conversation with one of the four memories. Returns the answer and what the keeping of the memory cost."""
    keeping = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    if way == "notebook":  # here the AI itself saves facts during the conversation
        return ask(client, person, question, memory, file=file)[0], keeping
    memory.db.executescript(TABLES)
    tools = Tools(person, memory)
    answer, _, _ = ask(client, person, question, memory, file=file, tools=tools, more_rules=RULES,
                       notebook=what_is_remembered(way, tools, question), tool_list=TOOLS_WITHOUT_NOTEBOOK)
    remember(client, way, tools, question, answer, keeping)
    return answer, keeping
