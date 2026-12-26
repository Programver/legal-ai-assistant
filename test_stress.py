"""Checks that our two own tasks can be solved, and that typical mistakes fail. No OpenAI key needed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.append(str(ROOT / "VAIDH_Agentic_AI_Data_230" / "common"))

from check import matches  # noqa: E402

from sandbox import CaseTools, Sandbox  # noqa: E402

STRESS = ROOT / "experiments" / "stress"
CASES = {c["id"]: c for c in json.loads((STRESS / "cases.json").read_text())}
EXPECTED = json.loads((STRESS / "expected.json").read_text())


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
