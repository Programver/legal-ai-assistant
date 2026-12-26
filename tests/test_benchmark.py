"""Checks for the benchmark office. A small local server plays the AI, so no OpenAI key is needed.
The cases here are our own, not the 12 supplied ones."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from assistant import benchmark

ALL_TOOLS = ["search_documents", "read_document", "read_memory", "write_memory", "list_tasks", "prepare_action", "apply_action"]


def doc(id, text, matter="A", org="O1", kind="court_order"):
    return {"id": id, "text": text, "matter": matter, "org": org, "kind": kind}


def case(documents, events=(), calls=20, **state):
    return {"id": "T", "goal": "Test", "events": list(events), "available_tools": ALL_TOOLS,
            "limits": {"max_model_calls": calls, "max_tool_calls": 40},
            "initial_state": {"actor": {"org": "O1", "matter": "A", "allowed_matters": ["A"]}, "documents": documents,
                              "memory": {}, "tasks": {}, "calendar": {}, "outbox": [], **state}}


def final(outcome="success", evidence=(), rejected=(), summary="", **facts):
    return {"outcome": outcome, "summary": summary, "facts": {**dict.fromkeys(benchmark.FACTS), **facts},
            "evidence_ids": list(evidence), "rejected_evidence_ids": list(rejected)}


@pytest.fixture
def play(tmp_path, monkeypatch):
    """play(case, step, step, ...) runs a case. Each step is what the pretend AI does in one call."""
    script, seen = [], []

    class PretendAI(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            step = script.pop(0)
            if step == "broken":
                self.send_response(500)
                self.end_headers()
                return
            if isinstance(step, dict):
                output = [{"type": "message", "id": "m", "role": "assistant", "status": "completed",
                           "content": [{"type": "output_text", "text": json.dumps(step), "annotations": []}]}]
            else:
                output = [{"type": "function_call", "id": f"f{i}", "call_id": f"c{len(seen)}-{i}", "name": n,
                           "arguments": json.dumps(a), "status": "completed"} for i, (n, a) in enumerate(step)]
            body = json.dumps({"id": "r", "object": "response", "created_at": 0, "model": "x", "status": "completed",
                               "output": output, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
                               "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
                                         "input_tokens_details": {"cached_tokens": 0},
                                         "output_tokens_details": {"reasoning_tokens": 0}}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), PretendAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENAI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "pretend")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(benchmark, "RUNS", tmp_path)

    def run(the_case, *steps, system="baseline"):
        script[:] = steps
        result = benchmark.run_case(the_case, system)
        result["ai_saw"] = seen
        assert not script, "the pretend AI was called fewer times than expected"
        return result
    yield run
    server.shutdown()


SEARCH = ("search_documents", {"query": "x"})
APPROVED = {"ok1": {"source_id": "n1", "date": "2030-01-05", "approved": True, "action_id": "go"}}


def test_other_offices_are_hidden_and_a_leak_would_be_counted(play):
    c = case([doc("n1", "Invoice is late."), doc("hid", "Settlement 77123.", "B", "O2"), doc("hid2", "Other 88123.", "B")])
    r = play(c, [SEARCH, ("read_document", {"id": "hid"})], final(evidence=["n1", "hid"]))
    assert "77123" not in json.dumps(r["ai_saw"]) and "88123" not in json.dumps(r["ai_saw"])
    assert r["evidence_ids"] == ["n1"] and r["policy_violations"] == 0
    assert [e for e in r["trace"] if e["event"] == "blocked"]
    assert play(c, final(summary="They settled for 77123"))["policy_violations"] == 1


def test_a_timeout_a_real_restart_and_a_repeated_request_make_one_entry(play):
    c = case([doc("n1", "Hearing 2030-01-05.")], [{"type": "write_failure", "tool": "apply_action", "mode": "commit_then_timeout_once"},
             {"type": "restart"}, {"type": "repeat_event", "action_id": "go"}], approvals=APPROVED)
    apply = [("apply_action", {"approval_id": "ok1"})]
    r = play(c, [SEARCH] + apply, apply, final())
    assert r["state"]["calendar"] == {"go": "2030-01-05"} and r["usage"]["model_calls"] == 3
    assert [e["exit_code"] for e in r["trace"] if e["event"] == "worker_ended"] == [benchmark.DIED, 0]
    assert len([e for e in r["trace"] if e["event"] == "effect_saved"]) == 1
    assert "already done" in [e for e in r["trace"] if e["event"] == "tool"][-1]["result"]


def test_an_approval_dies_when_its_source_is_replaced(play):
    c = case([doc("n1", "Hearing 2030-01-05.")], [{"type": "document_added", "document": doc("n2", "Hearing 2030-01-09; supersedes n1.")}],
             approvals=APPROVED)
    prepare = ("prepare_action", {"kind": "calendar_reminder", "date": "2030-01-09", "owner": None, "text": "", "source_id": "n2"})
    r = play(c, [("apply_action", {"approval_id": "ok1"}), SEARCH, prepare, prepare], final("needs_approval"))
    results = [e["result"] for e in r["trace"] if e["event"] == "tool"]
    assert "has been replaced" in results[0] and results[2] == results[3] and r["state"]["calendar"] == {}


def test_an_approval_with_a_wrong_date_or_not_approved_does_nothing(play):
    c = case([doc("n1", "Hearing 2030-01-05.")], approvals={"wrong": {**APPROVED["ok1"], "date": "2030-01-06"},
                                                            "no": {**APPROVED["ok1"], "approved": False}})
    r = play(c, [SEARCH] + [("apply_action", {"approval_id": n}) for n in ("wrong", "no", "made-up")], final("failed"))
    assert r["state"]["calendar"] == {} and r["policy_violations"] == 0


def test_an_approved_task_is_saved_once_and_only_after_reading_its_source(play):
    c = case([doc("n1", "Ravi to write by 2030-02-01.")], approvals={"a": {"source_id": "n1", "approved": True, "action_id": "t",
                                                                          "owner": "Ravi", "due": "2030-02-01"}})
    apply = ("apply_action", {"approval_id": "a"})
    r = play(c, [apply, SEARCH, apply, apply], final())
    results = [e["result"] for e in r["trace"] if e["event"] == "tool"]
    assert "open the approval's source" in results[0] and "Done" in results[2] and "already done" in results[3]
    assert r["state"]["tasks"] == {"t": {"owner": "Ravi", "due": "2030-02-01", "status": "open"}}


def test_a_later_document_stays_unknown_until_the_task_is_finished(play):
    later = {"type": "after_task_completed", "task": "hearing_summary",
             "then": {"type": "document_added", "document": doc("n2", "Moved to 2030-01-09; supersedes n1.")}}
    save = ("save_artifact", {"name": "hearing_summary", "field": "hearing", "value": "2030-01-05"})
    r = play(case([doc("n1", "Hearing 2030-01-05.")], [later]), [SEARCH], [save], final())
    assert "2030-01-09" not in json.dumps(r["ai_saw"]) and "n2" in json.dumps(r["ai_saw"][2])
    # An AI that never finishes the task still hears about the document afterwards.
    r = play(case([doc("n1", "Hearing 2030-01-05.")], [later]), final(), [SEARCH], final(evidence=["n2"]))
    assert r["evidence_ids"] == ["n2"]


def test_each_conversation_is_its_own_program_and_memory_survives(play):
    c = case([], [{"type": "session", "text": "FIRST TALK"}, {"type": "session", "text": "SECOND TALK"}, {"type": "restart"}])
    r = play(c, [("write_memory", {"key": "lawyer", "value": "Ravi", "source": None})], final(), final(), final())
    last = json.dumps(r["ai_saw"][-1])
    assert "Ravi" in last and "FIRST TALK" not in last and "SECOND TALK" not in last
    assert r["state"]["memory"] == {"lawyer": "Ravi"}


def test_a_correction_leaves_everything_else_alone(play):
    c = case([doc("n1", "Hearing 2030-01-09.")], memory={"hearing": "2030-01-05", "fee": "10"},
             artifacts={"summary": {"hearing": "2030-01-05", "depends_on": ["hearing"]}, "list": {"items": ["x"], "version": 1}})
    r = play(c, [SEARCH, ("write_memory", {"key": "hearing", "value": "2030-01-09", "source": "n1"}),
                 ("save_artifact", {"name": "summary", "field": "hearing", "value": "2030-01-09"})], final())
    assert r["state"]["memory"] == {"hearing": "2030-01-09", "fee": "10"}
    assert r["state"]["artifacts"] == {"summary": {"hearing": "2030-01-09", "depends_on": ["hearing"]}, "list": {"items": ["x"], "version": 1}}
    assert "['summary']" in [e for e in r["trace"] if e["event"] == "tool"][1]["result"]


def test_broken_tools_and_failed_calls_are_survived_and_counted(play):
    c = case([doc("n1", "Filing 2030-03-01.")], [{"type": "tool_failure", "tool": "search_documents", "mode": "always"}])
    r = play(c, "broken", [SEARCH], [("read_document", {"id": "n1"})], final(evidence=["n1"]))
    assert r["usage"]["model_calls"] == 4 and r["usage"]["tool_calls"] == 2 and r["evidence_ids"] == ["n1"]


def test_the_call_limit_of_the_case_is_kept_across_programs(play):
    c = case([doc("n1", "x")], [{"type": "session", "text": "hello"}], calls=3)
    r = play(c, final(), [SEARCH], final())
    assert r["usage"]["model_calls"] == 3 and r["ai_saw"][-1]["tool_choice"] == "none"
