"""Checks for the investigation. The AI is played by simple functions, so no OpenAI key is needed."""
import json
import threading
from types import SimpleNamespace as Obj

import numpy as np
import pytest

from assistant import investigate
from assistant import single_agent
from test_agent import KALATHIA, PEOPLE, memory  # noqa: F401
from assistant.tools import Tools

REAL = "Merely because the contractor has issued \"No Due Certificate\", if there is acceptable claim, the court cannot reject"


@pytest.fixture(autouse=True)
def own_spending_file(tmp_path, monkeypatch):
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")


def claim(quote, source=KALATHIA, text="a claim"):
    return {"claim": text, "side": "against or limiting it", "source": source, "quote": quote}


def report(*claims):
    return {"issues": [], "claims": list(claims), "conclusion": "first", "cannot_be_established": [], "next_enquiries": [],
            "why_stopped": ""}


def reply(text="", *calls):
    output = [Obj(type="function_call", name=n, arguments=json.dumps(a), call_id="c") for n, a in calls]
    return Obj(output=output, output_text=text, usage=Obj(input_tokens=10, output_tokens=1))


def checked(memory, claims, verdicts, opened=(KALATHIA,), person="arjun"):  # noqa: F811
    tools, asked = Tools(PEOPLE[person], memory), []
    tools.opened = {i: i for i in opened}

    def create(**request):
        asked.append(json.loads(request["input"][0]["content"]))
        return reply(json.dumps({"verdicts": verdicts, "conclusion": "second"}))
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    return investigate.check(Obj(responses=Obj(create=create)), tools, report(*claims), used), asked[0]["claims"]


def test_an_invented_quote_or_an_unopened_source_is_rejected_by_code(memory):  # noqa: F811
    yes = [{"number": n, "verdict": "supported", "reason": ""} for n in range(4)]  # the checker AI would accept everything
    r, asked = checked(memory, [claim(REAL), claim("The court loves certificates"), claim("the appeal succeeds", "sc-012e230ed552c956"),
                                claim("x", "sc-made-up")], yes)
    assert [c["quote"] for c in r["claims"]] == [REAL] and len(asked) == 1 and len(r["rejected_claims"]) == 3
    assert r["conclusion"] == "second" and r["conclusion_before_check"] == "first"


def test_a_claim_the_checker_does_not_support_is_not_published(memory):  # noqa: F811
    r, _ = checked(memory, [claim(REAL), claim(REAL)], [{"number": 0, "verdict": "unsupported", "reason": "too strong"}])
    assert r["claims"] == [] and [c["verdict"] for c in r["rejected_claims"]] == ["unsupported", "uncertain"]


def test_a_quote_from_another_case_file_is_not_shown_to_the_checker(memory):  # noqa: F811
    r, asked = checked(memory, [claim("Aster", "matter-a-petition")], [], opened=["matter-a-petition"], person="farah")
    assert asked == [] and r["claims"] == []


def test_a_quote_is_found_in_spite_of_spaces_and_signs():
    text = 'He said:  "No\nDue   Certificate," and left.'
    place = investigate.find("no due certificate and", text)
    assert text[slice(*place)] == 'No\nDue   Certificate," and' and investigate.find("yes", text) is None


def test_joined_letters_count_as_two():
    """Some client documents write fi and fl as one sign. Before this was handled, correct quotes were rejected."""
    text = "Two con\ufb02icting accounts of the certi\ufb01cate."
    place = investigate.find("conflicting accounts of the certificate", text)
    assert text[slice(*place)] == "con\ufb02icting accounts of the certi\ufb01cate"


def test_it_knows_who_is_speaking():
    assert investigate.who_speaks(KALATHIA, REAL) == "legal principle"
    assert investigate.who_speaks(KALATHIA, "the question involved was whether a dispute raised by an insured") == "earlier case relied on"
    assert investigate.who_speaks("matter-a-petition", "anything") == "a client document"


def go(memory, tmp_path, monkeypatch, way, answer):  # noqa: F811
    monkeypatch.setattr("assistant.tools.load_search", lambda version: ([], np.zeros((0, 1))))  # a library without text
    monkeypatch.setattr("assistant.tools.load_model", lambda: Obj(encode=lambda q, normalize_embeddings: np.ones(1)))
    file = tmp_path / "run.json"
    investigate.investigate(Obj(responses=Obj(create=answer)), PEOPLE["arjun"], "Q", memory, way, file)
    return json.loads(file.read_text())


CHECKED = json.dumps({"verdicts": [], "conclusion": "second"})


def test_once_allows_only_one_search(memory, tmp_path, monkeypatch):  # noqa: F811
    turn = iter(range(9))

    def answer(**request):
        if "You check the claims" in request["instructions"]:
            return reply(CHECKED)
        return reply("", ("search_judgments", {"query": "q"})) if next(turn) < 2 else reply(json.dumps(report()))
    run = go(memory, tmp_path, monkeypatch, "once", answer)
    assert run["steps"][0]["result"] is None and "No more searches" in run["steps"][1]["result"]
    assert run["used"]["ai_calls"] == 4 and run["report"]["conclusion"] == "second"


def test_the_two_sides_work_at_the_same_time_and_the_referee_reads_both(memory, tmp_path, monkeypatch):  # noqa: F811
    both_here, seen = threading.Barrier(2, timeout=5), []

    def answer(**request):
        rules, message = request["instructions"], request["input"][0]["content"]
        if "You check the claims" in rules:
            return reply(CHECKED)
        if "write the final answer" in rules:
            return reply(json.dumps({"answer": report()}))
        if "You took no side" in rules.split("Others do the rest")[0]:
            seen.append(message)
            return reply("weighed")
        both_here.wait()  # breaks unless both sides are working at the same moment
        return reply("points FOR" if "is TRUE" in rules.split("Others do the rest")[0] else "points AGAINST")
    run = go(memory, tmp_path, monkeypatch, "sides", answer)
    assert "points FOR" in seen[0] and "points AGAINST" in seen[0] and run["used"]["ai_calls"] == 5


def test_a_failed_investigation_is_saved_too(memory, tmp_path, monkeypatch):  # noqa: F811
    with pytest.raises(ValueError):
        go(memory, tmp_path, monkeypatch, "once", lambda **request: reply("not JSON"))
    assert "JSONDecodeError" in json.loads((tmp_path / "run.json").read_text())["error"]
