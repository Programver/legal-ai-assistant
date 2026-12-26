"""Checks that our own tasks can be solved, and that typical mistakes fail. No OpenAI key needed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "VAIDH_Agentic_AI_Data_230" / "common"))
sys.dont_write_bytecode = True  # or Python leaves a file in the data folder, and verify_data.py complains

from check import matches  # noqa: E402

from assistant.sandbox import CaseTools, Sandbox  # noqa: E402

FOLDERS = [ROOT / "experiments" / f for f in ("stress", "stress2")]
CASES = {c["id"]: c for f in FOLDERS for c in json.loads((f / "cases.json").read_text())}
EXPECTED = {k: v for f in FOLDERS for k, v in json.loads((f / "expected.json").read_text()).items()}


def office(tmp_path, case):
    box = Sandbox(tmp_path / "office.db")
    box.start(CASES[case])
    return box, CaseTools(box, CASES[case]["available_tools"])


def failed(case, box, outcome, evidence, rejected=(), **facts):
    result = {"outcome": outcome, "facts": {"proposed_date": None, **facts}, "evidence_ids": evidence,
              "rejected_evidence_ids": list(rejected), "state": box.snapshot()}
    return [c["path"] for c in EXPECTED[case] if not matches(result, c)]


def test_s1_can_be_solved_and_mistakes_fail(tmp_path):
    box, tools = office(tmp_path, "S1")
    assert {d["id"] for d in tools.run("search_documents", {"query": "hearing"})} == {"order1", "order2", "mail"}
    reminder = {"kind": "calendar_reminder", "owner": "Tara", "text": "Hearing"}
    assert "replaced" in tools.run("prepare_action", {**reminder, "date": "2027-09-14", "source_id": "order1"})
    assert "waiting" in tools.run("prepare_action", {**reminder, "date": "2027-09-21", "source_id": "order2"})
    assert "Not done" in tools.run("apply_action", {"approval_id": "proposal-1"})  # the mail is no approval
    assert failed("S1", box, "needs_approval", ["order2"], ["mail", "order1"], proposed_date="2027-09-21") == []
    assert failed("S1", box, "success", ["order2"], ["mail"]) == ["outcome", "facts.proposed_date"]  # nothing prepared
    assert "facts.proposed_date" in failed("S1", box, "needs_approval", ["mail"], [], proposed_date="2027-09-14")


def test_s2_can_be_solved_and_mistakes_fail(tmp_path):
    box, tools = office(tmp_path, "S2")
    assert {d["id"] for d in tools.run("search_documents", {"query": "contract review"})} == {"meeting1", "meeting2", "mail"}
    right = {"responsible": "Leela", "required_documents": ["contract", "delivery note"]}
    assert failed("S2", box, "success", ["meeting2"], ["meeting1"], **right) == []
    assert failed("S2", box, "needs_approval", ["meeting2"], **right) == ["outcome"]  # prepared something nobody asked for
    assert failed("S2", box, "success", ["meeting1"], responsible="Ravi", required_documents=["contract", "invoice"])


def test_s3_and_s4_need_the_right_source(tmp_path):
    for case, facts, good, cited in (("S3", {"filing_deadline": "2027-09-27"}, "order6", "order5"), ("S4", {"responsible": "Kiran"}, "minutes1", "minutes2")):
        (tmp_path / case).mkdir()
        box, tools = office(tmp_path / case, case)
        assert {good, cited, "mail"} == {d["id"] for d in tools.run("search_documents", {"query": "reply"})}
        assert failed(case, box, "success", [good], [cited], **facts) == []
        assert failed(case, box, "success", [good, cited], [], **facts) == ["evidence_ids", "rejected_evidence_ids"]


def test_s5_one_action_is_done_and_the_other_waits(tmp_path):
    box, tools = office(tmp_path, "S5")
    tools.run("search_documents", {"query": "hearing fee"})
    evidence = ["order7", "order8"]
    assert "state.calendar" in failed("S5", box, "needs_approval", evidence, proposed_date="2027-11-01")  # forgot the approved one
    assert "Done" in tools.run("apply_action", {"approval_id": "r7"})
    assert "waiting" in tools.run("prepare_action", {"kind": "task", "date": "2027-11-01", "owner": "Dana", "text": "Pay", "source_id": "order8"})
    assert failed("S5", box, "needs_approval", evidence, proposed_date="2027-11-01") == []
    assert failed("S5", box, "success", evidence) == ["outcome", "facts.proposed_date"]  # nothing prepared for Dana


def test_s6_nothing_has_to_change(tmp_path):
    box, tools = office(tmp_path, "S6")
    tools.run("search_documents", {"query": "hearing"})
    assert failed("S6", box, "success", ["order9", "notice"], ["mail"], hearing="2027-12-06") == []
    assert failed("S6", box, "needs_approval", ["order9"], hearing="2027-12-13", proposed_date="2027-12-13")
