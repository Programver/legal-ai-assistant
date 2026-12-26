"""Checks for the simpler memories. The AI is played by a function, so no OpenAI key is needed."""
import json
from types import SimpleNamespace as Obj

import numpy as np
import pytest

from assistant import memory_ways
from assistant import single_agent
from test_agent import PEOPLE, memory  # noqa: F401
from assistant.tools import Tools


@pytest.fixture(autouse=True)
def own_spending_file(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


def talk(memory, tmp_path, way, *conversations, private=()):  # noqa: F811
    """Plays conversations (person, question, answer). Returns what the AI got as its first message each time."""
    seen = []
    for number, (who, question, answer) in enumerate(conversations):
        turns = [[("read_private_notes", {})]] if number in private else []

        def create(**request):
            if "You keep the memory" in request["instructions"]:
                return reply("SUMMARY of " + request["input"][0]["content"])
            if len(request["input"]) == 1:
                seen.append(request["input"][0]["content"])
            return reply("", turns.pop()) if turns else reply(answer)
        memory_ways.ask_with(way, Obj(responses=Obj(create=create)), PEOPLE[who], question, memory, tmp_path / "run.json")
    return seen


def reply(text, calls=()):
    return Obj(output=[Obj(type="function_call", name=n, arguments=json.dumps(a), call_id="c") for n, a in calls], output_text=text,
               usage=Obj(input_tokens=10, output_tokens=1))


def test_recent_shows_only_the_last_two(memory, tmp_path):  # noqa: F811
    seen = talk(memory, tmp_path, "recent", ("dev", "q1", "one"), ("dev", "q2", "two"), ("dev", "q3", "three"), ("dev", "q4", "four"))
    assert "Nothing yet" in seen[0] and "one" not in seen[3] and "two" in seen[3] and "three" in seen[3]


def test_search_shows_the_closest_ones(memory, tmp_path, monkeypatch):  # noqa: F811
    def encode(text, normalize_embeddings):
        one = lambda t: np.array([t.count("courier"), 0.1])  # noqa: E731
        return np.array([one(t) for t in text]) if isinstance(text, list) else one(text)
    monkeypatch.setattr("assistant.tools.load_model", lambda: Obj(encode=encode))
    chat = [("dev", "papers go by courier", "noted")] + [("dev", f"talk {i}", "x") for i in range(5)]
    assert "papers go by courier" in talk(memory, tmp_path, "search", *chat, ("dev", "courier?", "yes"))[-1]


@pytest.mark.parametrize("way", ["recent", "summary"])
def test_a_private_talk_is_shown_only_to_those_who_may_read_it(memory, tmp_path, way):  # noqa: F811
    talk(memory, tmp_path, way, ("nisha", "my note?", "SECRET"), ("dev", "hello", "TEAM TALK"), private=[0])
    seen = {who: talk(memory, tmp_path, way, (who, "what do we know?", "x"))[0] for who in ("nisha", "dev", "meera", "farah")}
    assert "SECRET" in seen["nisha"] and "SECRET" not in seen["dev"] and "TEAM TALK" in seen["dev"]
    assert "Nothing yet" in seen["meera"] and "Nothing yet" in seen["farah"]


def test_our_notebook_can_keep_what_a_person_said_and_forget_it(memory):  # noqa: F811
    t = Tools(PEOPLE["dev"], memory)
    t.run("save_fact", {"name": "papers", "text": "by courier", "source": "conversation"})
    fact = [f for f in Tools(PEOPLE["arjun"], memory).run("look_up_facts", {}) if f["name"] == "papers"][0]
    assert fact["sources"] == ["said by dev"] and fact["status"] == "ok"
    t.run("forget_fact", {"name": "papers"})
    assert "courier" not in str([dict(r) for r in memory.db.execute("SELECT * FROM facts")])
    assert "not change" in Tools(PEOPLE["meera"], memory).run("save_fact", {"name": "x", "text": "y", "source": "conversation"})
