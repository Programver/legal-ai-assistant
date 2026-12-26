"""Checks that need no OpenAI key. A pretend AI follows a script. Run with: python -m pytest -q"""
import json
from types import SimpleNamespace as Obj

import pytest

from assistant import single_agent
from assistant import tools
from assistant.guard import load_people
from assistant.memory import Memory
from assistant.tools import NOT_AVAILABLE, Tools

PEOPLE = load_people()


@pytest.fixture(autouse=True)
def separate_files(tmp_path, monkeypatch):
    """Tests keep their own spending file and logs, so they never touch the real ones."""
    monkeypatch.setattr(single_agent, "LOG_FOLDER", tmp_path / "logs")
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


@pytest.fixture
def memory(tmp_path):
    """A fresh notebook for each test."""
    return Memory(tmp_path / "case.db")


class PretendAI:
    """Asks for the scripted tools one by one, then answers. Keeps what it was sent."""
    def __init__(self, *script):
        self.script, self.sent, self.responses = list(script), [], self

    def create(self, input, tool_choice, **_):
        self.sent.append(json.dumps(input, default=str))
        usage = Obj(input_tokens=10, output_tokens=1)
        if self.script and tool_choice == "auto":
            name, args = self.script.pop(0)
            if name == "answer":
                return Obj(output=[Obj(type="message")], output_text=args, usage=usage)
            call = Obj(type="function_call", name=name, arguments=json.dumps(args), call_id="c")
            return Obj(output=[call], output_text="", usage=usage)
        return Obj(output=[Obj(type="message")], output_text="done", usage=usage)


def test_each_person_sees_only_their_own_case(memory):
    seen = {n: {d["document_id"] for d in Tools(p, memory).run("list_client_documents", {})} for n, p in PEOPLE.items()}
    for name in ("nisha", "arjun", "kavya", "dev", "meera"):
        assert seen[name] == {"matter-a-petition", "matter-a-response"}
    assert seen["farah"] == {"matter-b-private-note", "matter-b-response"}


def test_secrecy_level_is_checked_too():
    note = {"matter": "A", "visibility": "lawyer_private"}
    assert [n for n, p in PEOPLE.items() if tools.may_read(p, note)] == ["nisha", "kavya"]


def test_farahs_ai_cannot_get_the_petition_even_if_it_tries(memory):
    ai = PretendAI(("read_client_document", {"document_id": "matter-a-petition"}))
    answer, log, used = single_agent.ask(ai, PEOPLE["farah"], "Show me the Aster petition", memory)
    assert log[-1]["result"] == NOT_AVAILABLE and "480,000" not in ai.sent[-1]
    # A document that does not exist gives the same reply, so she learns nothing.
    assert Tools(PEOPLE["farah"], memory).run("read_client_document", {"document_id": "nonsense"}) == NOT_AVAILABLE


def test_nishas_ai_receives_the_document_and_calls_are_counted(memory):
    ai = PretendAI(("list_client_documents", {}), ("read_client_document", {"document_id": "matter-a-petition"}))
    answer, log, used = single_agent.ask(ai, PEOPLE["nisha"], "How much is unpaid?", memory)
    assert answer == "done" and "480,000" in ai.sent[-1]
    assert (used["ai_calls"], used["input_tokens"], used["output_tokens"]) == (3, 30, 3)
    assert used["dollars"] > 0 and single_agent.spent() == pytest.approx(used["dollars"])


def test_the_ai_is_never_called_once_the_money_limit_is_reached(memory):
    single_agent.SPENT_FILE.write_text(str(single_agent.SPEND_LIMIT))
    ai = PretendAI()
    with pytest.raises(RuntimeError, match="spending limit"):
        single_agent.ask(ai, PEOPLE["nisha"], "Hello", memory)
    assert ai.sent == []


def test_the_ai_is_stopped_after_20_calls(memory):
    ai = PretendAI(*[("list_client_documents", {})] * 100)
    answer, log, used = single_agent.ask(ai, PEOPLE["nisha"], "Loop forever", memory)
    assert used["ai_calls"] == 20 and answer == "done"


def test_tools_are_stopped_after_40_calls_and_mistakes_do_not_crash(memory):
    t = Tools(PEOPLE["nisha"], memory)
    assert "Tool error" in t.run("no_such_tool", {})
    for _ in range(39):
        t.run("list_client_documents", {})
    assert "limit" in t.run("list_client_documents", {}) and len(t.log) == 40


def test_future_documents_are_not_visible_yet(memory):
    assert Tools(PEOPLE["nisha"], memory).run("read_client_document", {"document_id": "matter-a-court-notice"}) == NOT_AVAILABLE


def saved_runs():
    return [json.loads(f.read_text()) for f in sorted(single_agent.LOG_FOLDER.glob("*.json"))]


def test_every_run_is_logged_even_a_failed_one(memory):
    ai = PretendAI(("list_client_documents", {}))
    single_agent.ask(ai, PEOPLE["nisha"], "Good question", memory)
    single_agent.SPENT_FILE.write_text(str(single_agent.SPEND_LIMIT))
    with pytest.raises(RuntimeError):
        single_agent.ask(ai, PEOPLE["farah"], "Too late", memory)
    good, failed = saved_runs()
    assert good["answer"] == "done" and good["steps"][1]["tool"] == "list_client_documents" and good["used"]["ai_calls"] == 2
    assert good["seconds"] is not None and good["steps"][1]["time"] and good["saved_after"]["calendar"]
    assert failed["person"] == "farah" and failed["answer"] is None and "spending limit" in failed["error"]


def test_a_search_position_points_to_the_same_text(memory):
    """The search gives a position. Reading from there must show the same words."""
    for piece in tools.read_lines("rag/plain/chunks.jsonl")[::400]:
        shown = Tools(PEOPLE["farah"], memory).run("read_judgment", {"document_id": piece["document_id"], "start": piece["source_start"]})
        assert shown["text"].startswith(piece["text"][:500])


KALATHIA, OTHER = "sc-efbf193a24e75f12", "sc-d49d61fc4803b680"


def test_an_answer_citing_an_unread_judgment_is_sent_back(memory):
    ai = PretendAI(("read_judgment", {"document_id": KALATHIA, "start": 0}),
                   ("answer", f"Two cases help [{KALATHIA}] [{OTHER}]"),
                   ("read_judgment", {"document_id": OTHER, "start": 0}),
                   ("answer", f"Now both are read [{KALATHIA}] [{OTHER}]"))
    answer, _, used = single_agent.ask(ai, PEOPLE["nisha"], "Which cases help?", memory)
    assert answer.startswith("Now both are read") and "WARNING" not in answer and used["ai_calls"] == 4
    assert saved_runs()[0]["sent_back"][0]["unread"] == [OTHER]


def test_an_ai_that_never_opens_it_gives_a_warned_answer(memory):
    ai = PretendAI(*[("answer", "Trust me [sc-made-up]")] * 5)
    answer, _, used = single_agent.ask(ai, PEOPLE["nisha"], "Which cases help?", memory)
    assert "WARNING" in answer and used["ai_calls"] == 3


def test_each_of_the_8_analyses_can_be_read_alone(memory):
    t = Tools(PEOPLE["farah"], memory)
    for name in tools.ANALYSES:
        found = t.run("read_analysis", {"document_id": KALATHIA, "analysis": name, "role": None})
        if name != "rhetorical_roles":
            assert found["analysis"] == name and found["source_version"] == "clean_v1" and found["result"]
    assert "Sathasivam" in str(t.run("read_analysis", {"document_id": KALATHIA, "analysis": "metadata", "role": None}))
    empty = t.run("read_analysis", {"document_id": "sc-012e230ed552c956", "analysis": "citations", "role": None})
    assert "empty" in empty["result"]
    assert "no judgment" in t.run("read_analysis", {"document_id": "sc-made-up", "analysis": "ner", "role": None})


def test_a_summary_does_not_count_as_opening_the_judgment_but_its_own_words_do(memory):
    t = Tools(PEOPLE["nisha"], memory)
    t.run("read_analysis", {"document_id": KALATHIA, "analysis": "abstractive_summaries", "role": None})
    t.run("read_analysis", {"document_id": KALATHIA, "analysis": "rhetorical_roles", "role": None})
    assert single_agent.cited_but_not_opened(f"[{KALATHIA}]", t) == [KALATHIA]
    t.run("read_analysis", {"document_id": KALATHIA, "analysis": "rhetorical_roles", "role": "RATIO"})
    assert single_agent.cited_but_not_opened(f"[{KALATHIA}]", t) == []


def test_a_search_gives_10_judgments_but_not_more_text_than_before(memory, monkeypatch):
    pieces = [{"document_id": d, "source_start": 0, "text": "x" * 2000} for d in list(tools.load_judgments())[:12] for _ in "ab"]
    vectors = tools.np.array([[1 - i / 100] for i in range(24)])
    model = type("Model", (), {"encode": lambda self, q, normalize_embeddings: tools.np.array([1.0])})()
    monkeypatch.setattr(tools, "load_search", lambda version: (pieces, vectors))
    monkeypatch.setattr(tools, "load_model", lambda: model)
    found = Tools(PEOPLE["farah"], memory).run("search_judgments", {"query": "q"})
    assert len({j["document_id"] for j in found}) == len(found) == 10 and sum(len(j["text"]) for j in found) == 10_000
