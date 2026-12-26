"""Checks for the notebook. No OpenAI key needed."""
import json
import subprocess
import sys

import pytest

from assistant.guard import load_people
from assistant.memory import Memory
from assistant.tools import Tools

PEOPLE = load_people()
PRIVATE, INTERNAL = "A-COUNSEL-739", "A-DRAFT-482"  # texts hidden in Nisha's private note and the internal draft


@pytest.fixture
def memory(tmp_path):
    return Memory(tmp_path / "case.db")


def notebook(memory, name, private=True):
    t = Tools(PEOPLE[name], memory)
    notes = t.run("read_private_notes", {}) if private else []
    return t.run("look_up_facts", {}) + (notes if isinstance(notes, list) else [])


def save(memory, who, name, text, source):
    t = Tools(PEOPLE[who], memory)
    t.run("read_client_document", {"document_id": source})
    return t.run("save_fact", {"name": name, "text": text, "source": source})


def test_a_different_program_still_knows_the_fact(memory, tmp_path):
    save(memory, "nisha", "unpaid", "Aster claims INR 400,000 is unpaid", "matter-a-petition")
    code = f"from assistant.memory import Memory; print([f['text'] for f in Memory({str(tmp_path / 'case.db')!r}).facts()])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert "INR 400,000 is unpaid" in out


def test_only_facts_from_the_changed_document_become_outdated(memory):
    save(memory, "nisha", "paid", "Horizon claims it paid in full", "matter-a-response")
    save(memory, "nisha", "unpaid", "Aster claims INR 400,000 is unpaid", "matter-a-petition")
    memory.arrive("matter-a-response", "v2")
    memory.arrive("matter-a-response", "v2")  # arriving twice changes nothing
    status = {f["name"]: f["status"] for f in notebook(memory, "nisha")}
    assert status["paid"].startswith("OUTDATED") and status["unpaid"] == "ok"
    # Correcting it clears the mark and leaves the other fact alone.
    save(memory, "nisha", "paid", "Horizon now says something else", "matter-a-response")
    facts = {f["name"]: f for f in notebook(memory, "nisha")}
    assert facts["paid"]["status"] == "ok" and facts["paid"]["sources"] == ["matter-a-response@v2"]
    assert facts["unpaid"]["fact"] == "Aster claims INR 400,000 is unpaid"
    assert [f["text"] for f in memory.facts("replaced")] == ["Horizon claims it paid in full"]


def test_old_versions_can_still_be_read(memory):
    memory.arrive("matter-a-response", "v2")
    t = Tools(PEOPLE["nisha"], memory)
    assert t.run("read_client_document", {"document_id": "matter-a-response"})["version"] == "v2"
    old = t.run("read_client_document", {"document_id": "matter-a-response", "version": "v1"})
    assert (old["version"], old["newest_version"]) == ("v1", "v2")


@pytest.mark.parametrize("name, private, internal", [("nisha", True, True), ("kavya", True, True),
    ("arjun", False, True), ("dev", False, True), ("meera", False, False), ("farah", False, False)])
def test_each_person_sees_only_their_notes(memory, name, private, internal):
    text = json.dumps(notebook(memory, name))
    assert (PRIVATE in text, INTERNAL in text) == (private, internal)


def test_private_notes_are_not_shown_unless_asked_for(memory):
    assert PRIVATE not in json.dumps(notebook(memory, "nisha", private=False))


def test_what_is_written_after_seeing_a_private_note_stays_private(memory):
    t = Tools(PEOPLE["nisha"], memory)
    t.run("read_private_notes", {})
    t.run("read_client_document", {"document_id": "matter-a-petition"})
    assert "lawyer_private" in t.run("save_fact", {"name": "plan", "text": "SECRET PLAN", "source": "matter-a-petition"})
    assert "SECRET PLAN" in json.dumps(notebook(memory, "kavya"))
    for name in ("arjun", "dev", "meera", "farah"):
        assert "SECRET PLAN" not in json.dumps(notebook(memory, name))
    # Correcting it later, without the private note, does not make it less secret.
    assert "lawyer_private" in save(memory, "nisha", "plan", "SECRET PLAN 2", "matter-a-petition")


def test_a_fact_needs_a_source_that_was_really_opened(memory):
    t = Tools(PEOPLE["nisha"], memory)
    for source in ("", "matter-a-petition", "made-up"):
        assert "Not saved" in t.run("save_fact", {"name": "x", "text": "y", "source": source})


def test_meera_cannot_change_the_notebook(memory):
    assert "not change" in save(memory, "meera", "x", "y", "matter-a-petition")
    assert "not change" in Tools(PEOPLE["meera"], memory).run("forget_fact", {"name": "NOTE-INTERNAL-01"})


def test_forgetting_removes_every_version_and_nothing_else(memory, tmp_path):
    save(memory, "nisha", "wrong", "WRONG ONE", "matter-a-petition")
    save(memory, "nisha", "wrong", "WRONG TWO", "matter-a-petition")
    save(memory, "nisha", "right", "RIGHT", "matter-a-petition")
    assert Tools(PEOPLE["dev"], memory).run("forget_fact", {"name": "wrong"}) == "Forgotten."
    left = json.dumps(memory.facts() + memory.facts("replaced"))
    assert "WRONG" not in left and "RIGHT" in left and PRIVATE in left
