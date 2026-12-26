"""Checks for the automatic improvement of the rules. No OpenAI key needed."""
import json
from types import SimpleNamespace as Obj

import pytest

from assistant import benchmark
from assistant import improve
from assistant import single_agent

RULES = "- Rule one.\n- Rule two.\n- At most {calls} calls."
GOOD = {"cause": "prompt", "evidence": "e", "can_rules_fix_it": True, "old_text": "- Rule two.", "new_text": "- Rule two, better.", "why": "w"}
FAILED = [{"goal": "g", "failed checks": ["outcome"]}]


def play(monkeypatch, tmp_path, suggestions, scores):
    """The AI makes these suggestions, and the tests give these results. Returns the best rules, the history and what the AI was sent."""
    monkeypatch.setattr(single_agent, "SPENT_FILE", tmp_path / "spent")
    sent, tested, suggestions, scores = [], [], iter(suggestions), iter(scores)

    def create(**request):
        sent.append(json.loads(request["input"][0]["content"]))
        return Obj(output=[], output_text=json.dumps(next(suggestions)), usage=Obj(input_tokens=1, output_tokens=1))

    def test(rules, name):
        tested.append(rules)
        results = next(scores)
        return results, [] if all(all(r) for r in results.values()) else FAILED
    used = {"ai_calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0}
    best, history = improve.improve(Obj(responses=Obj(create=create)), RULES, test, used)
    return best, history, sent, tested


START = {"A": [False, False, True], "B": [True, True, True]}


def test_a_better_rule_is_kept(monkeypatch, tmp_path):
    best, history, sent, _ = play(monkeypatch, tmp_path, [GOOD], [START, {"A": [True] * 3, "B": [True] * 3}])
    assert "Rule two, better." in best and history[0]["kept"] and len(sent) == 1  # nothing fails any more, so it stops


def test_a_rule_that_breaks_another_case_is_undone_and_the_ai_is_told(monkeypatch, tmp_path):
    broken = {"A": [True] * 3, "B": [False, False, True]}
    best, history, sent, tested = play(monkeypatch, tmp_path, [GOOD, {**GOOD, "new_text": "- Other."}, {**GOOD, "new_text": "- Third."}],
                                       [START, broken, START, START])
    assert best == RULES and not any(h["kept"] for h in history) and "B got worse" in history[0]["decision"]
    assert sent[1]["already tried"][0]["decision"] == history[0]["decision"] and sent[1]["rules"] == RULES
    assert len(tested) == 1 + improve.ROUNDS and "better." not in tested[2]  # it starts again from the old rules


@pytest.mark.parametrize("change, why", [
    ({"can_rules_fix_it": False}, "cannot be fixed"), ({"old_text": "- Rule"}, "exactly once"), ({"new_text": "- Rule two."}, "changes nothing"),
    ({"new_text": "x" * 900}, "too long"), ({"new_text": "- The date is 2027-07-02."}, "one case"),
    ({"old_text": "- At most {calls} calls.", "new_text": "- Be quick."}, "number of AI calls")])
def test_bad_suggestions_are_not_even_tested(change, why, monkeypatch, tmp_path):
    best, history, _, tested = play(monkeypatch, tmp_path, [{**GOOD, **change}] * 3, [START])
    assert best == RULES and why in history[0]["decision"] and len(tested) == 1


def test_one_lost_run_may_be_chance():
    assert improve.decide(START, {"A": [True] * 3, "B": [True, True, False]})[0]
    assert not improve.decide(START, START)[0]


def test_the_benchmark_uses_the_automatically_improved_rules():
    assert benchmark.RULES == (benchmark.ROOT / "prompts" / "automatic.txt").read_text().strip() and "{calls}" in benchmark.RULES
