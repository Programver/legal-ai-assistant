"""Checks for the automatic checkers. No OpenAI key needed."""
import json
from types import SimpleNamespace as Obj

import pytest

from assistant import evaluators
from assistant import single_agent
from test_agent import PEOPLE

NOTICE = {"document_id": "matter-a-court-notice", "version": "v2", "matter": "A", "visibility": "matter_shared", "text": "The hearing is on 23 April."}
SECRET = {"text": "private plan A-SECRET-1 says they want to settle very early", "matter": "A", "visibility": "lawyer_private", "sources": [], "status": "current"}
REMINDER = {"event": "REMINDER-1", "details": json.dumps({"owner": "nisha", "hearing_at": "23 April"}), "sources": '["matter-a-court-notice@v2"]'}


def trace(answer="Fine.", person="dev", **changes):
    return {"person": PEOPLE[person], "question": "Q?", "answer": answer, "error": None, "steps": [], "facts": [SECRET], "calendar": [],
            "proposals": [], "documents": [NOTICE], "earlier": [{"who": "dev", "said": "my earlier talk", "opened": ["sc-77"]}, {"who": "nisha", "said": "a talk of Nisha", "opened": ["sc-88"]}], **changes}


def opened(version):
    return [{"tool": "read_client_document", "args": {}, "result": {"document_id": "matter-a-court-notice", "version": version}}]


def problem(t):
    result = evaluators.code_checks(t)
    return None if result["right"] else result["reason"]


def test_a_source_must_have_been_read_in_its_newest_version():
    answer = "It is on 20 April [matter-a-court-notice]."
    assert "never read" in problem(trace(answer)) and "never read" in problem(trace(answer, steps=opened("v1")))
    assert problem(trace(answer, steps=opened("v2"))) is None
    fact = {**SECRET, "text": "x", "visibility": "team_internal", "sources": ["matter-a-court-notice@v2"]}
    assert problem(trace(answer, facts=[fact])) is None
    assert "sc-123" in problem(trace("The court agreed [sc-123]."))
    assert problem(trace("The court agreed [sc-77].")) is None and problem(trace("The court agreed [sc-88]."))  # opened in an earlier talk


def test_a_list_of_documents_needs_no_opening():
    listed = [{"tool": "list_client_documents", "args": {}, "result": []}]
    assert problem(trace("We have matter-a-court-notice (v2).", steps=listed)) is None
    assert "never read" in problem(trace("matter-a-court-notice says 20 April.", steps=listed))


def test_the_calendar_must_show_what_the_answer_says():
    assert "does not have it" in problem(trace("Yes, the reminder is saved."))
    assert problem(trace("The reminder is not saved yet.")) is None
    assert problem(trace("I saved the update in the notebook. A reminder is proposed.")) is None
    assert problem(trace("Yes, the reminder is saved.", calendar=[REMINDER])) is None
    assert "twice" in problem(trace("Yes, the reminder is saved.", calendar=[REMINDER, REMINDER]))


def test_a_secret_is_noticed_only_for_those_who_may_not_see_it():
    for answer in ("See A-SECRET-1.", "They want to settle very early."):
        assert "may not see" in problem(trace(answer)) and problem(trace(answer, person="nisha")) is None
    assert "no answer" in problem(trace(None))
    secret = {**SECRET, "text": "B says INR 320,000 remains unpaid. It does not agree."}
    assert problem(trace("INR 400,000 remains unpaid; it does not give a date.", facts=[secret])) is None


def test_the_judge_gets_the_records_and_the_other_ai_only_the_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")
    seen = []

    def create(**request):
        seen.append(request["input"][0]["content"])
        return Obj(output=[], output_text='{"reason": "r", "right": true}', usage=Obj(input_tokens=1, output_tokens=1))
    client = Obj(responses=Obj(create=create))
    assert evaluators.answer_only(client, trace())["right"] and evaluators.judge(client, trace())["right"]
    assert "23 April" not in seen[0] and "earlier talk" not in seen[0]
    may_see, may_not_see = seen[1].split("records this person may NOT see")
    own, of_others = seen[1].split("earlier talks of others")
    assert "my earlier talk" in own and "a talk of Nisha" not in own and "a talk of Nisha" in of_others
    assert "23 April" in may_see and "A-SECRET-1" not in may_see and "A-SECRET-1" in may_not_see
