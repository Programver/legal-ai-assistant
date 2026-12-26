"""Checks for saving reminders. No OpenAI key needed."""
import json
import subprocess
import sys

import pytest

from assistant.actions import Actions
from assistant.guard import load_people
from assistant.memory import Memory
from assistant.tools import TOOL_LIST, Tools

PEOPLE = load_people()
NOTICE = "matter-a-court-notice"
FIRST = {"title": "Hearing preparation", "owner": "nisha", "remind_at": "2026-04-19T10:00:00+05:30",
         "hearing_at": "2026-04-20T11:00:00+05:30", "location": "Room 2"}
SECOND = {**FIRST, "remind_at": "2026-04-22T10:00:00+05:30", "hearing_at": "2026-04-23T11:00:00+05:30",
          "location": "Room 3"}


@pytest.fixture
def office(tmp_path):
    """The office after the first court notice has arrived."""
    memory = Memory(tmp_path / "case.db")
    memory.arrive(NOTICE, "v1")
    return Actions(memory)


def reminders(office):
    return [json.loads(r["details"])["remind_at"][:10] for r in office.db.execute("SELECT * FROM calendar")
            if r["event"].startswith("REMINDER")]


def propose(office, who="dev", details=FIRST, version="v1"):
    return office.propose(PEOPLE[who], details, f"{NOTICE}@{version}")


def approve(office, number=1, who="nisha"):
    return office.decide(PEOPLE[who], number, True)


def save(office, number=1, who="dev"):
    return office.save(PEOPLE[who], number)


def in_another_program(tmp_path, moment=None, number=1):
    """Save a proposal in a separate program, which dies at the given moment."""
    crash = f"a.interrupt = lambda m: os._exit(9) if m == {moment!r} else None\n" if moment else ""
    code = ("import os\nfrom assistant.actions import Actions\nfrom assistant.guard import load_people\nfrom assistant.memory import Memory\n"
            f"a = Actions(Memory({str(tmp_path / 'case.db')!r}))\n{crash}print(a.save(load_people()['dev'], {number}))")
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)


def test_the_whole_story_ends_with_one_reminder_on_22_april(office, tmp_path):
    before = [dict(r) for r in office.db.execute("SELECT * FROM calendar")]
    propose(office)
    approve(office)
    office.memory.arrive(NOTICE, "v2")  # the hearing moves after the approval, before the saving
    assert "changed after the approval" in save(office) and reminders(office) == []
    propose(office, details=SECOND, version="v2")
    assert "not approved" in save(office, 2)  # the old approval does not cover the new reminder
    approve(office, 2)
    assert in_another_program(tmp_path, "after commit", 2).wait() == 9  # it dies right after saving
    assert "already saved" in in_another_program(tmp_path, number=2).communicate()[0]
    assert reminders(office) == ["2026-04-22"]
    after = [dict(r) for r in office.db.execute("SELECT * FROM calendar WHERE event NOT LIKE 'REMINDER%'")]
    assert before == after and len(before) == 1


def test_a_crash_after_saving_does_not_save_twice(office, tmp_path):
    propose(office)
    approve(office)
    program = in_another_program(tmp_path, "after commit")
    assert program.wait() == 9 and program.stdout.read() == ""  # it died without telling anyone
    assert "already saved" in in_another_program(tmp_path).communicate()[0]
    assert reminders(office) == ["2026-04-19"]


def test_a_crash_before_saving_leaves_nothing_half_done(office, tmp_path):
    propose(office)
    approve(office)
    assert in_another_program(tmp_path, "before commit").wait() == 9
    assert reminders(office) == []
    assert "Saved" in in_another_program(tmp_path).communicate()[0]
    assert reminders(office) == ["2026-04-19"]


def test_programs_saving_at_the_same_moment_save_once(office, tmp_path):
    propose(office)
    approve(office)
    answers = [p.communicate()[0] for p in [in_another_program(tmp_path) for _ in range(5)]]
    assert sum(a.startswith("Saved") for a in answers) == 1 and sum("already saved" in a for a in answers) == 4
    assert reminders(office) == ["2026-04-19"]


def test_nothing_is_saved_without_the_right_approval(office):
    propose(office)
    assert "not approved" in save(office)
    for who in ("dev", "arjun", "kavya"):
        assert "may not approve" in approve(office, who=who)
    for who in ("meera", "farah"):  # they cannot even learn that the proposal exists
        assert approve(office, who=who) == save(office, who=who) == save(office, 99) == "There is no such proposal available to you."
    office.decide(PEOPLE["nisha"], 1, False)
    assert "Already decided" in approve(office) and "not approved" in save(office)
    assert reminders(office) == []


def test_an_approval_covers_only_the_exact_details(office):
    propose(office)
    approve(office)
    with office.db:
        office.db.execute("UPDATE proposals SET details=?", (json.dumps(SECOND),))
    assert "not exactly what was approved" in save(office) and reminders(office) == []


def test_an_outdated_proposal_cannot_be_approved(office):
    propose(office)
    office.memory.arrive(NOTICE, "v2")
    assert "Not approved" in approve(office)
    assert "newer version" in propose(office)


def test_the_same_reminder_is_not_proposed_twice(office):
    propose(office)
    assert "already exists as proposal 1" in propose(office, details={**FIRST, "title": "Other words"})
    approve(office)
    save(office)
    assert "status is: saved" in propose(office)


@pytest.mark.parametrize("wrong", [{"owner": "nobody"}, {"owner": "farah"}, {"owner": "meera"},
    {"remind_at": "2026-04-19T10:00:00"}, {"remind_at": "2026-04-21T10:00:00+05:30"}])
def test_wrong_details_are_refused(office, wrong):
    assert "Not proposed" in propose(office, details={**FIRST, **wrong})


def test_meera_and_farah_cannot_propose(office):
    assert "may not" in propose(office, "meera") and "may not" in propose(office, "farah")


def test_the_ai_has_no_way_to_approve(office):
    assert not [t["name"] for t in TOOL_LIST if "decide" in t["name"] or t["name"].startswith("approve")]
    assert "Tool error" in Tools(PEOPLE["nisha"], office.memory).run("decide", {"number": 1, "approve": True})


def test_the_ai_must_open_the_source_and_is_told_when_no_reply_came(office):
    t = Tools(PEOPLE["dev"], office.memory)
    assert "Open the client document" in t.run("propose_reminder", {**FIRST, "source": NOTICE})
    t.run("read_client_document", {"document_id": NOTICE})
    assert "Proposal 1 is waiting" in t.run("propose_reminder", {**FIRST, "source": NOTICE})
    approve(office)

    def no_reply(moment):
        if moment == "after commit":
            raise TimeoutError
    t.actions.interrupt = no_reply
    assert "may or may not have been saved" in t.run("save_approved_reminder", {"number": 1})
    seen = t.run("look_up_calendar", {})
    assert "REMINDER-1" in [e["event"] for e in seen["calendar"]] and seen["proposals"][0]["status"] == "saved"
    assert reminders(office) == ["2026-04-19"]


def test_a_reminder_written_after_a_private_note_stays_private(office):
    t = Tools(PEOPLE["nisha"], office.memory)
    t.run("read_private_notes", {})
    t.run("read_client_document", {"document_id": NOTICE})
    t.run("propose_reminder", {**FIRST, "source": NOTICE})
    assert office.look_up(PEOPLE["kavya"])["proposals"] and not office.look_up(PEOPLE["dev"])["proposals"]


# ---- a saved reminder whose hearing moves ----

def test_a_saved_reminder_is_replaced_only_after_a_new_approval(office, tmp_path):
    propose(office)
    approve(office)
    save(office)
    office.memory.arrive(NOTICE, "v2")
    propose(office, details=SECOND, version="v2")
    assert json.loads(office.proposal(PEOPLE["nisha"], 2)["details"])["replaces"] == ["REMINDER-1"]  # the person sees this
    assert "not approved" in save(office, 2) and reminders(office) == ["2026-04-19"]  # still the old one
    approve(office, 2)
    assert in_another_program(tmp_path, "before commit", 2).wait() == 9
    assert reminders(office) == ["2026-04-19"]  # a crash in the middle: neither lost nor doubled
    assert in_another_program(tmp_path, "after commit", 2).wait() == 9
    assert "already saved" in save(office, 2) and reminders(office) == ["2026-04-22"]
    assert "replaced" in save(office, 1) and reminders(office) == ["2026-04-22"]
    assert office.db.execute("SELECT COUNT(*) FROM calendar WHERE event LIKE 'CAL-%'").fetchone()[0] == 1


# ---- an approval that arrives with its exact words ----

def payload(details=FIRST, **changes):
    return {"operation": "create_calendar_reminder", "matter": "A", **details, **changes}


def approve_exactly(office, who="nisha", version="v1", **changes):
    return office.approve_exactly(PEOPLE[who], payload(**changes), f"{NOTICE}@{version}")


def test_an_exact_approval_covers_only_its_own_words(office):
    propose(office, details={**FIRST, "title": "Other words"})
    assert "Proposal 2 is approved" in approve_exactly(office)
    assert "replaced" in save(office, 1) and "Saved" in save(office, 2)
    assert "already exists" in approve_exactly(office)  # the same message arriving twice changes nothing
    assert reminders(office) == ["2026-04-19"]


def test_an_exact_approval_is_refused_when_it_should_be(office):
    propose(office)
    assert "may not" in approve_exactly(office, "dev") and "may not" in approve_exactly(office, matter="B")
    assert "not known" in approve_exactly(office, operation="send_email")
    office.memory.arrive(NOTICE, "v2")
    assert "has changed" in approve_exactly(office)
    assert office.proposal(PEOPLE["nisha"], 1)["status"] == "waiting" and reminders(office) == []


def test_an_exact_approval_must_mention_that_it_replaces_a_saved_reminder(office):
    approve_exactly(office)
    save(office)
    office.memory.arrive(NOTICE, "v2")
    assert "Not approved" in approve_exactly(office, version="v2", details=SECOND)
    assert reminders(office) == ["2026-04-19"] and office.proposal(PEOPLE["nisha"], 2)["status"] == "waiting"


def test_a_reminder_is_also_replaced_when_only_the_room_changes(office):
    approve_exactly(office)
    save(office)
    office.memory.arrive(NOTICE, "v2")
    assert "already exists" in propose(office, version="v2")
    propose(office, version="v2", details={**FIRST, "location": "Room 9"})
    approve(office, 2)
    save(office, 2)
    assert reminders(office) == ["2026-04-19"] and "Room 9" in office.proposal(PEOPLE["nisha"], 2)["details"]
