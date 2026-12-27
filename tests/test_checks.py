"""The two checks of the generic agent: is the number on the page, and is every point of the review answered."""
import asyncio
import copy

import pytest

from regret.engine import EXAMPLE
from regret.generic import REMINDERS, ModelToolbox, changed_parts, generic_tools, points
from regret.local import options
from regret.pages import ON_PAGE, UNREADABLE
from tests.test_engine import gold_facts

URL = "https://example.org/tax"
PAGE = "In 2023 the basic rate of income tax was 20% and the Class 4 rate was 9%. The limit is £12,570 a year."
REVIEW = "Good model.\n\n1. **No repairs.** Cars break.\n   - in 2020 more\n2. **No tax.**\n\n3. The price is old."


def box(page=PAGE, **more):
    b = ModelToolbox(ask=None, read=lambda url: page, **more)
    b.pages_seen, b.facts = URL, gold_facts()
    return b


def source(**change):
    return {**dict(name="tax_free", value=12570, low=12570, high=12570, unit="GBP/year", month="2023-04", kind="source", url=URL,
                   note="personal allowance", number_on_page="£12,570"), **change}


def test_a_source_must_be_on_the_page():
    b = box()
    got = b.run("save_fact", source())
    assert got["check"] == ON_PAGE and "limit is" in got["page_text"] and b.checks["tax_free"]["number"] == "£12,570"
    for wrong in ("£13,570", "", "a lot"):
        with pytest.raises(ValueError):
            b.run("save_fact", source(name="other", number_on_page=wrong))
    assert "other" not in b.facts


def test_a_calculated_number_needs_all_its_parts_on_the_page():
    b = box()
    tax = dict(name="profit_tax", value=0.29, low=0.29, high=0.29, unit="share")
    b.run("save_fact", source(**tax, number_on_page="20% and 9%"))
    with pytest.raises(ValueError, match="is not there"):
        b.run("save_fact", source(**tax, number_on_page="20% and 6%"))


def test_a_page_that_we_cannot_read_is_accepted_but_marked():
    b = box(page=None)
    assert b.run("save_fact", source())["check"] == UNREADABLE and "tax_free" in b.facts


def test_guesses_need_no_page_and_remove_an_old_check():
    b = box()
    b.run("save_fact", source())
    assert "check" not in b.run("save_fact", source(kind="guess", number_on_page="", low=12000))
    assert not b.checks


def test_an_unknown_url_is_never_opened_and_a_page_is_opened_once():
    opened = []
    b = box()
    b.read = lambda url: opened.append(url) or PAGE
    with pytest.raises(ValueError, match="search results"):
        b.run("save_fact", source(url="https://example.org/invented"))
    b.run("save_fact", source())
    b.run("save_fact", source(name="again"))
    assert opened == [URL]


def test_the_tool_asks_for_the_number():
    schema = next(t for t in generic_tools() if t["name"] == "save_fact")["input_schema"]
    assert "number_on_page" in schema["properties"] and "number_on_page" in schema["required"]


def test_points_are_counted():
    assert points(REVIEW) == [1, 2, 3]
    assert points("## 1) One\n**2. Two**\n2020. a year\n") == [1, 2]
    assert points("The model is good enough.") == []


def stop(b):
    hook = options(b, 5, 1.0, show=lambda *_: None).hooks["Stop"][0].hooks[0]
    return asyncio.run(hook({"hook_event_name": "Stop", "stop_hook_active": False}, None, {"signal": None}))


def reply(b, point, answer="not_changed", parts=(), why="it cannot change the answer"):
    return b.run("answer_review", {"answers": [dict(point=point, answer=answer, parts=list(parts), why=why)]})


def test_the_agent_cannot_finish_before_it_answers_the_review():
    b = box(reviewer=lambda text: REVIEW)
    assert stop(b) == {}
    assert b.run("run_model", copy.deepcopy(EXAMPLE))["review_points_without_answer"] == [1, 2, 3]
    assert "[1, 2, 3]" in stop(b)["reason"]
    assert reply(b, 2)["review_points_without_answer"] == [1, 3]
    for bad in (dict(point=9), dict(point=1, why="no")):
        with pytest.raises(ValueError):
            reply(b, **bad)
    reply(b, 1), reply(b, 3)
    assert stop(b) == {} and set(b.review_answers) == {1, 2, 3}


def test_changed_means_really_changed():
    b = box(reviewer=lambda text: REVIEW)
    b.run("run_model", copy.deepcopy(EXAMPLE))
    with pytest.raises(ValueError, match="nothing"):
        reply(b, 1, "changed", ["car repair"])  # it only says so
    without = {**EXAMPLE, "luck": [], "steps": [s for s in EXAMPLE["steps"] if s["name"] != "car repair"]}
    b.run("run_model", copy.deepcopy(without))
    with pytest.raises(ValueError, match="car repair"):
        reply(b, 1, "changed", ["car repair", "invented"])
    with pytest.raises(ValueError, match="needs the names"):
        reply(b, 1, "changed")
    reply(b, 1, "changed", ["car repair"])
    assert "car repair" in changed_parts(b.models[0], b.models[1]) and not changed_parts(b.models[1], b.models[1])


def test_no_review_and_broken_review_ask_for_nothing():
    def fail(text):
        raise RuntimeError("no internet, 1. try again")
    for reviewer in (None, fail, lambda text: "Good enough."):
        b = box(reviewer=reviewer)
        b.run("run_model", copy.deepcopy(EXAMPLE))
        assert stop(b) == {}


def test_reminders_end():
    b = box(reviewer=lambda text: REVIEW)
    b.run("run_model", copy.deepcopy(EXAMPLE))
    answers = [stop(b) for _ in range(REMINDERS + 1)]
    assert all(answers[:-1]) and answers[-1] == {}


def test_the_report_shows_answers_and_checks(capsys):
    from regret.__main__ import report
    b = box(reviewer=lambda text: REVIEW)
    b.run("save_fact", source())
    b.run("run_model", copy.deepcopy(EXAMPLE))
    reply(b, 1, why="the reviewer is wrong here")
    report(b)
    shown = capsys.readouterr().out
    assert "the reviewer is wrong here" in shown and "did not answer these points: [2, 3]" in shown and "1 of 1" in shown


def test_an_exact_number_cannot_come_from_memory():
    b = box()
    wage = dict(name="min_wage", value=7.83, low=7.83, high=7.83, unit="number", month="2019-01", kind="guess", url="", note="")
    with pytest.raises(ValueError, match="cannot be a guess"):
        b.save_fact(**wage)
    b.save_fact(**{**wage, "low": 7.5, "high": 8.2})
    b.save_fact(**{**wage, "name": "index", "value": 1, "low": 1, "high": 1})


def test_a_money_fact_may_have_rate_in_its_name():
    # it happened in a real run: "rates_line" (business rates, a British tax) was refused, and the next model failed
    b = box()
    line = dict(name="rates_line", value=15000, low=13500, high=16500, unit="GBP/year", month="2019-01", kind="guess", url="", note="")
    b.save_fact(**line)
    with pytest.raises(ValueError, match="as a share"):
        b.save_fact(**{**line, "name": "loan_rate", "value": 9.89, "low": 9, "high": 11, "unit": "1/year"})
