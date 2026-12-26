"""Checks for reacting to new documents. The AI is played by a list of answers, so no OpenAI key is needed."""
import json
from types import SimpleNamespace as Obj

import pytest

import single_agent
import workflow
from actions import Actions
from test_actions import FIRST, NOTICE, SECOND
from test_agent import PEOPLE, memory  # noqa: F401

MESSAGE = ("matter-a-informal-date", "v1")


@pytest.fixture(autouse=True)
def own_spending_file(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


class Script:
    """Each item is one turn: a list of tool calls, or the final review."""
    def __init__(self, *turns):
        self.turns, self.requests, self.responses = list(turns), [], self

    def create(self, **request):
        self.requests.append(json.loads(json.dumps(request, default=str)))
        turn = self.turns.pop(0)
        calls = turn if isinstance(turn, list) else []
        return Obj(output=[Obj(type="function_call", name=n, arguments=json.dumps(a), call_id="c") for n, a in calls],
                   output_text="" if calls else json.dumps(turn), usage=Obj(input_tokens=10, output_tokens=1))


def review(*steps):
    return {"what_changed": "x", "next_steps": list(steps)}


def step(source=NOTICE, **changes):
    return {"title": "Ask", "what": "Which time?", "kind": "ask", "owner": None, "due": None, "urgency": "today", "waits_for": None,
            "source": source, **changes}


def react(memory, tmp_path, way, ai, *arrived, person="nisha"):  # noqa: F811
    for a in arrived:
        memory.arrive(*a)
    return workflow.react(ai, PEOPLE[person], arrived, memory, way, tmp_path / "review.json", "9 April 2026")


def test_reactive_never_calls_the_ai_and_adaptive_skips_a_mere_message(memory, tmp_path):  # noqa: F811
    assert react(memory, tmp_path, "reactive", Script(), (NOTICE, "v1"))["review"] is None  # an empty script would fail if used
    assert react(memory, tmp_path, "adaptive", Script(), MESSAGE)["review"] is None
    ai = Script(review())
    react(memory, tmp_path, "proactive", ai, MESSAGE)
    assert len(ai.requests) == 1


def test_adaptive_looks_only_at_what_is_worth_it(memory, tmp_path):  # noqa: F811
    ai = Script(review())
    done = react(memory, tmp_path, "adaptive", ai, (NOTICE, "v1"), MESSAGE)
    assert [d["review"] for d in done["decisions"]] == [True, False]
    asked = ai.requests[0]["input"][0]["content"]
    assert NOTICE in asked and "informal-date" not in asked


def test_a_message_is_reviewed_when_something_saved_depends_on_it():
    assert workflow.worth_a_review("client_message", ["fact: x"])[0] and workflow.worth_a_review(None, [])[0]


def test_a_moved_hearing_reaches_facts_and_proposals_but_nothing_is_saved_in_the_calendar(memory, tmp_path):  # noqa: F811
    memory.arrive(NOTICE, "v1")
    memory.save_fact("hearing", "20 April", [f"{NOTICE}@v1"], "A", "team_internal", "dev")
    office = Actions(memory)
    office.propose(PEOPLE["dev"], FIRST, f"{NOTICE}@v1")
    office.decide(PEOPLE["nisha"], 1, True)
    ai = Script([("read_client_document", {"document_id": NOTICE, "version": None})],
                [("save_fact", {"name": "hearing", "text": "23 April", "source": NOTICE}),
                 ("propose_reminder", {**SECOND, "source": NOTICE})], review(step()))
    done = react(memory, tmp_path, "adaptive", ai, (NOTICE, "v2"))
    assert done["decisions"][0]["affected"] == ["fact: hearing", "proposal: 1 (approved)"]
    assert [p["status"] for p in office.everything()["proposals"]] == ["replaced", "waiting"]
    assert len(office.everything()["calendar"]) == 1  # only the training that was there from the start
    facts = {f["name"]: f for f in memory.facts()}
    assert facts["hearing"]["text"] == "23 April" and facts["next step: Ask"]["sources"] == [f"{NOTICE}@v2"]


def test_a_review_has_no_tool_to_save_or_approve_and_cannot_see_another_case(memory, tmp_path):  # noqa: F811
    assert not {"save_approved_reminder", "read_private_notes", "forget_fact"} & {t["name"] for t in workflow.TOOLS}
    assert react(memory, tmp_path, "proactive", Script(), (NOTICE, "v1"), person="farah")["decisions"] == []


def test_a_next_step_without_an_opened_source_is_not_saved(memory, tmp_path):  # noqa: F811
    done = react(memory, tmp_path, "proactive", Script(review(step("matter-a-petition"))), (NOTICE, "v1"))
    assert "Not saved" in done["review"]["next_steps"][0]["saved"]
    assert not [f for f in memory.facts() if f["name"].startswith("next step")]


# ---- the small check of informal messages ----

def verdict(*answers):
    return {"messages": [{"number": i, "reason": "r", "matters": m} for i, m in enumerate(answers)]}


BANK = ("matter-a-bank-update", "v1")


def test_the_check_decides_which_messages_are_reviewed(memory, tmp_path):  # noqa: F811
    ai = Script(verdict(False, True), review())
    done = react(memory, tmp_path, "adaptive+check", ai, (NOTICE, "v1"), MESSAGE, BANK)
    assert [d["review"] for d in done["decisions"]] == [True, False, True] and done["check"]["used"]["ai_calls"] == 1
    small, full = (r["input"][0]["content"] for r in ai.requests)
    assert "SCHEDULING NOTICE" not in small and "old diary" in small and "bank-update" in full and "informal-date" not in full
    assert "tools" not in ai.requests[0] and "A-COUNSEL-739" not in small  # no tools, and no private note


def test_an_unimportant_message_costs_one_call_and_a_notice_alone_needs_no_check(memory, tmp_path):  # noqa: F811
    ai = Script(verdict(False))
    assert react(memory, tmp_path, "adaptive+check", ai, MESSAGE)["review"] is None and len(ai.requests) == 1
    assert react(memory, tmp_path, "adaptive+check", Script(review()), (NOTICE, "v1"))["check"] is None


def test_when_the_check_gives_no_answer_the_message_is_reviewed(memory, tmp_path):  # noqa: F811
    done = react(memory, tmp_path, "adaptive+check", Script(verdict(), review()), MESSAGE)
    assert done["decisions"][0]["review"] and done["review"]
