"""Checks for the lessons. The AI is played by a function, so no OpenAI key is needed."""
import json
from types import SimpleNamespace as Obj

import pytest

import lessons
import single_agent
from test_agent import PEOPLE, PretendAI, memory  # noqa: F401

GOOD = "When you save what one side claims, also save which proof is missing."


@pytest.fixture(autouse=True)
def own_spending_file(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


def a_run(**changes):
    step = {"tool": "save_fact", "args": {"name": "x", "text": "Horizon paid"}, "result": "Saved as team_internal."}
    return {"rules": "Be honest.", "question": "Who paid?", "answer": "Horizon says it paid but there is no proof in this file.", "steps": [step],
            "sent_back": [], "error": None, "most_secret_seen": "team_internal", **changes}


def learn(memory, lesson, run=None, kind="mistake"):  # noqa: F811
    def create(**request):
        text = json.dumps({"what_happened": "Horizon ...", "kind": kind, "lesson": lesson})
        return Obj(output=[], output_text=text, usage=Obj(input_tokens=1, output_tokens=1))
    return lessons.learn(Obj(responses=Obj(create=create)), memory, run or a_run(), "run 1")


def test_a_general_lesson_is_kept_and_shown_with_later_questions_of_any_case(memory, tmp_path):  # noqa: F811
    assert learn(memory, GOOD)["kept"]
    rules = []
    ai = Obj(responses=Obj(create=lambda **r: rules.append(r["instructions"]) or PretendAI().create(r["input"], "auto")))
    single_agent.ask(ai, PEOPLE["farah"], "Hello", memory, file=tmp_path / "run.json")
    assert GOOD in rules[0] and "Horizon ..." not in rules[0]  # what happened in the other case is not shown
    assert json.loads((tmp_path / "run.json").read_text())["lessons"] == [f"1 {GOOD}"]
    memory.unlearn(1)
    assert memory.lessons() == []


@pytest.mark.parametrize("lesson, why", [("Check that Horizon has proof.", "names"), ("Ask again after 10 April.", "number"),
    ("Remember that there is no proof in this file.", "copies"), ("Open sc-abc first.", "ID")])
def test_a_lesson_with_details_of_the_case_is_refused(memory, lesson, why):  # noqa: F811
    done = learn(memory, lesson)
    assert not done["kept"] and why in done["why_not"] and memory.lessons() == []


def test_nothing_is_learned_from_private_notes_or_from_nothing(memory):  # noqa: F811
    assert "private" in learn(memory, GOOD, a_run(most_secret_seen="lawyer_private"))["why_not"]
    simple = learn(memory, GOOD, a_run(steps=[]))
    assert not simple["kept"] and simple["used"]["ai_calls"] == 0
    assert not learn(memory, None, kind="nothing new")["kept"] and memory.lessons() == []


def test_there_are_never_too_many_lessons(memory):  # noqa: F811
    for _ in range(7):
        learn(memory, GOOD)
    assert len(memory.lessons()) == lessons.MOST_LESSONS
