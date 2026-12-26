"""Uses the page like a person, with a pretend AI. No OpenAI key needed."""
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import openai
import pytest
from streamlit.testing.v1 import AppTest

from assistant import single_agent
from assistant.actions import Actions
from assistant.guard import load_people
from assistant.memory import Memory

ROOT = Path(__file__).parent.parent
NOTICE = "matter-a-court-notice"


def reminder(day, hearing, room, source):
    return {"title": "Hearing", "owner": "nisha", "remind_at": f"2026-04-{day}T10:00:00+05:30", "hearing_at": f"2026-04-{hearing}T11:00:00+05:30",
            "location": room, "source": source}


@pytest.fixture
def office(tmp_path, monkeypatch):
    """A new office file and an AI that says fixed things."""
    file = tmp_path / "case.db"
    monkeypatch.setenv("OFFICE_FILE", str(file))
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")
    monkeypatch.setattr(single_agent, "LOG_FOLDER", tmp_path / "logs")
    sent, wishes = [], []  # wishes: tool calls that the AI makes next

    def create(**r):
        sent.append(r)
        usage, text = Obj(input_tokens=1, output_tokens=1), "The answer. [matter-a-petition]"
        form = r.get("text", {}).get("format", {}).get("name")
        if "tools" in r and wishes:
            tool, args = wishes.pop(0)
            return Obj(output=[Obj(type="function_call", name=tool, arguments=json.dumps(args), call_id="c")], output_text="", usage=usage)
        if form == "form":
            text = json.dumps({"reason": "No gap.", "steps": []})
        elif form == "review":
            text = json.dumps({"what_changed": "The court changed something.", "next_steps": []})
        elif form:
            text = json.dumps({"only_in_the_answer": [], "what_happened": "w", "kind": "mistake", "lesson": "Always save which proof is missing."})
        return Obj(output=[], output_text=text, usage=usage)
    monkeypatch.setattr(openai, "OpenAI", lambda **k: Obj(responses=Obj(create=create)))
    return Obj(file=file, sent=sent, wishes=wishes, memory=lambda: Memory(file))


def page(name):
    at = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    at.sidebar.selectbox[0].set_value(name).run()
    assert not at.exception
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    at.run()
    assert not at.exception, at.exception
    return at


def words(at):
    parts = [*at.markdown, *at.text, *at.caption, *at.info, *at.success, *at.warning, *at.error]
    return " ".join(str(x.value) for x in parts) + " ".join(t.value.to_string() for t in at.table)


def test_a_question_goes_through_the_reviewer_and_only_the_person_sees_the_answer(office):
    at = page("arjun")
    at.text_area[0].set_value("Who claims what?").run()
    click(at, "Ask")
    assert "The answer." in words(at) and "The reviewer said:" in words(at) and "No gap." in words(at)
    assert "Today is 6 April 2026. Who claims what?" in office.sent[0]["input"][0]["content"]
    at.sidebar.selectbox[0].set_value("farah").run()
    assert "The answer." not in words(at)


def test_story_messages_fill_the_box_and_the_linked_passage_is_added(office):
    at = page("kavya")
    choice = at.selectbox(key="choice-kavya")
    choice.set_value(next(o for o in choice.options if "favour one side" in o)).run()
    assert "Linked passage, sc-" in at.text_area[0].value


def test_the_whole_way_of_a_reminder(office):
    at = page("dev")
    click(at, "Let it arrive")
    office.wishes[:] = [("read_client_document", {"document_id": NOTICE, "version": None}), ("propose_reminder", reminder(19, 20, "Room 2", NOTICE))]
    click(at, "Let it arrive")
    assert "Day in the story: **8 April 2026**" in words(at) and "The court changed something." in words(at)
    assert "You cannot approve anything" in words(at) and not [b for b in at.button if b.label == "Approve"]

    at.sidebar.selectbox[0].set_value("nisha").run()
    click(at, "Approve")
    assert "19 April 2026, 10:00" in words(at) and "REMINDER-" in words(at)

    office.wishes[:] = [("read_client_document", {"document_id": NOTICE, "version": None}), ("propose_reminder", reminder(22, 23, "Room 3", NOTICE))]
    click(at, "Let it arrive")
    assert "It replaces the saved reminder" in words(at) and not [b for b in at.button if b.label == "Let it arrive"]
    click(at, "Approve")
    entries = [json.loads(e["details"]) for e in Actions(office.memory()).everything()["calendar"] if e["event"].startswith("REMINDER")]
    assert [e["remind_at"][:10] for e in entries] == ["2026-04-22"]  # one reminder, the right one


def test_nobody_sees_more_than_they_may(office):
    click(page("nisha"), "Let it arrive")
    farah, meera, nisha = (words(page(n)) for n in ("farah", "meera", "nisha"))
    for secret in ("A-COUNSEL-739", "A-DRAFT-482"):
        assert secret in nisha and secret not in farah + meera
    assert "Horizon" not in farah and "matter-a" not in farah and "B-LOTUS" not in meera + nisha


def test_a_lesson_waits_for_nisha(office):
    at = page("arjun")
    at.text_area[0].set_value("Who claims what?").run()
    office.wishes[:] = [("read_client_document", {"document_id": "matter-a-petition", "version": None}),
                        ("save_fact", {"name": "x", "text": "Aster claims it", "source": "matter-a-petition"})]
    click(at, "Ask")
    assert [x["status"] for x in office.memory().lessons()] == ["waiting"]
    at.sidebar.selectbox[0].set_value("nisha").run()
    click(at, "Keep it")
    assert "Lessons in use" in words(at) and [x["status"] for x in office.memory().lessons()] == ["approved"]


def test_starting_again_needs_a_yes_and_a_missing_key_is_explained(office, monkeypatch):
    at = page("nisha")
    start = next(b for b in at.button if b.label == "Back to the start of the story")
    assert start.disabled
    office.memory().save_fact("x", "a new fact", [], "A", "team_internal", "dev")
    at.checkbox[0].check().run()
    click(at, "Back to the start of the story")
    assert "a new fact" not in words(at)

    def no_key(**k):
        raise openai.OpenAIError("The api_key is missing.")
    monkeypatch.setattr(openai, "OpenAI", no_key)
    at.text_area[0].set_value("Hello").run()
    click(at, "Ask")
    assert "It did not work: The api_key is missing." in words(at)


def test_the_ai_has_no_way_to_approve():
    assert "decide" not in {t["name"] for t in single_agent.TOOL_LIST} and load_people()["nisha"]["may_approve_story_sandbox_actions"]
