"""The same regret several times. No LLM: the runs are prepared."""
import asyncio
import copy
import sys

import pytest

from regret import __main__ as command
from regret.engine import EXAMPLE
from regret.generic import ModelToolbox
from regret.many import Answers, ask_many, frame_of, summary, typical
from tests.test_engine import gold_facts

FRAME = {"labels": ["cafe", "job"], "currency": "GBP", "start": "2019-01", "end": "2026-12"}


def run(first=50_000, second=130_000, chance=0.1, error="", **frame):
    result = {"lives": [{"label": "cafe", "wealth_5_50_95": [0, first, 0]}, {"label": "job", "wealth_5_50_95": [0, second, 0]}],
              "first_minus_second_5_50_95": [0, first - second, 0], "chance_first_life_richer": chance, "what_matters": [{"input": "sales"}]}
    return {"models": [{"description": {**FRAME, **frame}}], "results": [result], "verdict": f"v{chance}", "error": error, "dollars": 1}


def test_the_same_winner_and_a_range_of_chances():
    text = summary([run(chance=0.01), run(first=60_000, chance=0.23), run(chance=0.1)])
    assert "'job' is richer in all 3 models, by 70,000 to 80,000" in text and "1% to 23%" in text and "not stable" in text


def test_close_chances_are_stable():
    assert "not stable" not in summary([run(chance=0.10), run(chance=0.12)])


def test_different_winners_are_said_clearly():
    text = summary([run(), run(first=200_000, chance=0.8), run(first=129_000, chance=0.5)])
    assert "do not agree: job 1, cafe 1, almost equal 1" in text and "in all" not in text


def test_almost_equal_lives():
    assert "almost equal in all 2 models" in summary([run(first=129_000), run(first=131_000)])


def test_unfinished_runs_are_not_counted_but_shown():
    text = summary([run(), run(chance=0.9, error="no money"), run(chance=0.12)])
    assert "1 of 3 runs did not finish" in text and "90%" not in text
    assert [line.split()[0] for line in text.splitlines() if "sales" in line] == ["1", "3"]  # the numbers of the real files
    assert "at least 2" in summary([run(), run(error="no money")])


def test_other_names_give_a_warning_and_other_money_is_refused():
    assert "warning" in summary([run(), run(labels=["own cafe", "office"])]) and "warning" not in summary([run(), run()])
    assert "cannot compare" in summary([run(), run(currency="PLN")])


def test_the_typical_run_is_in_the_middle():
    assert typical([run(chance=0.01), run(chance=0.23), run(chance=0.1), run(chance=0.9, error="x")])["verdict"] == "v0.1"
    assert typical([run(error="x")]) is None


def many(results, times=3, ask=lambda q: "Manchester"):
    """Every fake run asks one question if it does not know the answer."""
    calls = []

    async def one(number, prompt, ask, frame):
        calls.append((number, prompt, frame))
        if "Manchester" not in prompt:
            ask("\n? Where do you live?\n> ")
        return results[number - 1]
    return asyncio.run(ask_many("cafe!", times, one, ask, show=lambda *_: None)), calls


def test_the_user_answers_once_and_all_runs_have_the_same_frame():
    asked = []
    runs, calls = many([run()] * 3, ask=lambda q: asked.append(q) or "Manchester")
    assert len(asked) == 1 and len(runs) == 3
    assert calls[0][1:] == ("cafe!", None)
    for _, prompt, frame in calls[1:]:
        assert "Where do you live?\n  Answer: Manchester" in prompt and frame == FRAME
        assert "130" not in prompt and "sales" not in prompt  # no numbers and rules from the first run


def test_the_next_run_gives_the_frame_if_the_first_one_failed():
    broken = {"models": [], "results": [], "verdict": "", "error": "no internet", "dollars": 0}
    runs, calls = many([broken, run(), run()])
    assert [c[2] for c in calls] == [None, None, FRAME] and "1 of 3" in summary(runs)
    assert len(many([broken] * 3)[0]) == 3  # it ends


def test_a_refusal_is_not_repeated():
    refusal = {"models": [], "results": [], "verdict": "I cannot check love", "error": "", "dollars": 0.1}
    runs, calls = many([refusal] * 3)
    assert len(runs) == len(calls) == 1


def test_a_run_must_use_the_frame():
    frame = frame_of({"models": [{"description": EXAMPLE}]})
    box = ModelToolbox(ask=None, frame=frame)
    box.facts = gold_facts()
    with pytest.raises(ValueError, match="use exactly"):
        box.run("run_model", {**copy.deepcopy(EXAMPLE), "labels": ["a", "b"]})
    assert box.run("run_model", copy.deepcopy(EXAMPLE)) and len(box.models) == 1


def test_the_whole_command(tmp_path, monkeypatch, capsys):
    """Everything is real here, only the LLM is replaced."""
    async def fake_run(prompt, box, **kw):
        box.facts = gold_facts()
        box.run("run_model", copy.deepcopy(EXAMPLE))
        box.dollars = 0.5
        return "a warm joke"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(command, "run_local", fake_run)
    monkeypatch.setattr(command, "local_reviewer", lambda *_: None)
    monkeypatch.setattr(sys, "argv", ["regret", "--generic", "--times", "2", "gold!"])
    command.main()
    shown = capsys.readouterr().out
    assert "a warm joke" in shown and "The same regret 2 times" in shown and "$1.00" in shown
    folder = next((tmp_path / "runs").iterdir())
    assert {"run-1.json", "run-2.json", "run-1.txt", "run-2.txt", "run-1.png"} <= {p.name for p in folder.iterdir()}
    assert "Facts used" in (folder / "run-2.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("args", [["--times", "2"], ["--generic", "--times"], ["--generic", "--times", "9"], ["--generic", "--times", "x"],
                                  ["--team", "--generic", "--times", "2"]])
def test_wrong_options_stop_before_any_cost(args, monkeypatch):
    monkeypatch.setattr(command, "repeat", lambda *_: pytest.fail("must not start"))
    monkeypatch.setattr(sys, "argv", ["regret", *args])
    with pytest.raises(SystemExit):
        command.main()
