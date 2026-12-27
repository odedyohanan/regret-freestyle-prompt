"""The generic engine. First the answers that we can calculate by hand, then the checks that must refuse a bad model."""
import copy

import numpy as np
import pytest

from regret.engine import EXAMPLE, Model, formula, parse_unit, spread
from regret.generic import ModelToolbox, for_reviewer, generic_tools
from regret.tools import Fact


def exact(name, value, unit, month="2020-01", low=None, high=None):
    return Fact(name, value, value if low is None else low, value if high is None else high, unit, month, "guess", "", "")


def small(**change):
    """Borrow 1,200 at 12% a year, and pay 100 a month from a salary of 100."""
    same = lambda n: {"name": n, "first": [n], "second": [n]}
    step = lambda name, do, source, target, amount, when=None: dict(name=name, when=when, do=do, source=source, target=target, amount=amount)
    d = {"title": "t", "currency": "USD", "start": "2020-01", "end": "2020-12", "labels": ["a", "b"],
         "inputs": [same("salary"), same("rate"), same("credit")],
         "dates": [{"name": "borrow_at", "first": "2020-01", "second": None}], "luck": [],
         "accounts": [{"name": "cash", "kind": "money", "start": "0", "price": None},
                      {"name": "loan", "kind": "debt", "start": "0", "price": None}], "values": [],
         "steps": [step("borrow", "move", "loan", "cash", "credit", "now == borrow_at"),
                   step("interest", "move", "loan", "world", "loan * rate * month"),
                   step("salary", "move", "world", "cash", "salary * month"),
                   step("pay", "move", "cash", "loan", "min(salary * month, loan)")],
         "outcomes": [{"name": "free", "test": "loan == 0"}]}
    return {**d, **change}


FACTS = {f.name: f for f in (exact("salary", 100, "USD/month"), exact("rate", 0.12, "1/year"), exact("credit", 1200, "USD"))}


@pytest.mark.parametrize("change, text", [
    ({"labels": ["a", "b", "c"]}, "two different names"),                       # only two lives
    ({"accounts": [{"name": "cash", "kind": "money", "start": "0", "price": None},
                   {"name": "loan", "kind": "debt", "start": "0", "price": None},
                   {"name": "shop", "kind": "thing", "start": "0", "price": "profit"}]}, "name of an input"),  # no own price paths
])
def test_known_limits_of_the_language(change, text):
    with pytest.raises(ValueError, match=text):
        Model(small(**change), FACTS)


def test_a_loan_calculated_by_hand():
    got = Model(small(), FACTS).live("first", 1)
    debt = 1200.0
    for _ in range(12):
        debt = debt * 1.01 - 100
    assert got["debt"][-1][0] == pytest.approx(debt)
    assert got["wealth"][-1][0] == pytest.approx(1200 - debt)  # cash 1200 minus the rest of the loan


def test_wealth_changes_only_by_flows_from_the_world():
    # Book-keeping: start + everything from the world = end, when prices do not move. For each simulated person.
    f = gold_facts()
    for name in [n for n in f if n.startswith("gold_")]:
        f[name] = exact(name, 1300, "USD/oz", f[name].month)
    got = Model(EXAMPLE, f).live("first", 200)
    assert np.allclose(got["begin"] + sum(got["world"].values()), got["wealth"][-1])


def test_equal_lives_give_zero():
    d = small(dates=[{"name": "borrow_at", "first": "2020-01", "second": "2020-01"}])
    wild = {**FACTS, "salary": exact("salary", 100, "USD/month", low=50, high=200)}
    assert Model(d, wild).run(500)["first_minus_second_5_50_95"] == [0, 0, 0]


def test_low_and_high_mean_5_and_95_percent():
    z = np.random.default_rng(1).normal(0, 1, 200_000)
    for f in (exact("a", 0.25, "share", low=0.003, high=0.497), exact("b", 100, "USD", low=90, high=300),
              exact("c", 0, "1/year", low=-0.02, high=0.01)):
        how, by = spread([f], z)
        got = np.percentile(f.value * by if how == "times" else f.value + by, [5, 50, 95])
        assert got == pytest.approx([f.low, f.value, f.high], abs=0.02 * (f.high - f.low))


def test_units():
    assert parse_unit("1/year") == ({"month": -1}, 1 / 12)
    assert parse_unit("RUB/m2") == ({"RUB": 1, "m2": -1}, 1)
    assert parse_unit("share") == ({}, 1)
    for bad in ("GBP per month", "", "GBP/", "9.89%"):
        with pytest.raises(ValueError, match="cannot read the unit"):
            parse_unit(bad)


UNITS = {"loan": {"USD": 1}, "rate": {"month": -1}, "month": {"month": 1}, "now": {"month": 1}, "rub": {"RUB": 1}}


@pytest.mark.parametrize("text, why", [
    ("loan * rate + loan", "units do not match"),   # forgot "* month"
    ("loan + rub", "units do not match"),
    ("loan * 0.05", "has no source"),               # a hidden constant
    ("loan / 12", "has no source"),
    ("sallary * month", "unknown name"),
    ("__import__('os').system('ls')", "not allowed"),
    ("loan.real", "not allowed"),
    ("open(loan)", "unknown function"),
    ("[1 for x in loan]", "not allowed"),
    ("loan +", "cannot read"),
])
def test_bad_formulas_are_refused(text, why):
    with pytest.raises(ValueError, match=why):
        formula(text, UNITS)


def broken(change):
    d = copy.deepcopy(small())
    change(d)
    return d


@pytest.mark.parametrize("change, why", [
    (lambda d: d["steps"][2].update(do="set", source=None), "money cannot appear from nowhere"),
    (lambda d: d["accounts"][0].update(start="credit if borrow_at == 0 else 0"), "same wealth"),
    (lambda d: d["steps"][3].update(amount="salary * month * 2 * 2 * 2 * 2"), "goes below zero"),
    (lambda d: d["steps"][2].update(amount="0 - salary * month"), "is negative"),
    (lambda d: d["inputs"][0].update(first=["nobody"]), "no saved fact"),
    (lambda d: d["steps"][1].update(amount="loan * rate"), "units do not match"),
    (lambda d: d["steps"][1].update(amount="loan * (loan / loan)"), "not a number"),
])
def test_bad_models_are_refused(change, why):
    with pytest.raises(ValueError, match=why):
        Model(broken(change), FACTS).run(10)


def test_strange_things_give_a_warning():
    d = small()
    d["dates"].append({"name": "forgotten", "first": None, "second": None})
    assert any("forgotten is never used" in w for w in Model(d, FACTS).warnings)


def gold_facts():
    rows = [("gold_2018", 1300, "USD/oz", "2018-01"), ("gold_2021", 1800, "USD/oz", "2021-01"),
            ("gold_2024", 2600, "USD/oz", "2024-12"), ("saved_per_month", 100, "USD/month", "2018-01"),
            ("bank_rate", 0.01, "1/year", "2018-01"), ("repair_cost", 50, "USD", "2018-01"),
            ("car_breaks_per_year", 0.5, "1/year", "2018-01")]
    return {n: exact(n, v, u, m) for n, v, u, m in rows}


def test_the_example_for_the_llm_works_and_does_not_help_with_loans():
    got = Model(EXAMPLE, gold_facts()).run(500)
    assert got["chance_first_life_richer"] == 1 and got["warnings"] == []  # gold doubled, the bank paid 1%
    assert "debt" not in [a["kind"] for a in EXAMPLE["accounts"]]


def test_the_reviewer_sees_the_model_once_and_its_words_go_back():
    seen = []
    box = ModelToolbox(reviewer=lambda text: seen.append(text) or "you forgot taxes")
    box.facts = gold_facts()
    first, second = box.run("run_model", EXAMPLE), box.run("run_model", EXAMPLE)
    assert first["review"] == "you forgot taxes" and "review" not in second and len(seen) == 1
    assert "gold_2021" in seen[0] and "paths" not in first and len(box.models) == 2
    assert first["what_matters"] == []  # all facts are exact here


def test_a_broken_reviewer_does_not_lose_the_result():
    def fail(text):
        raise RuntimeError("no internet")
    box = ModelToolbox(reviewer=fail)
    box.facts = gold_facts()
    assert "no internet" in box.run("run_model", EXAMPLE)["review"]


def test_units_are_checked_when_a_fact_is_saved():
    with pytest.raises(ValueError, match="cannot read the unit"):
        ModelToolbox().run("save_fact", vars(exact("rent", 700, "GBP per month")))


def test_the_generic_agent_runs_through_the_sdk():
    import asyncio
    from claude_agent_sdk import ResultMessage
    from regret.generic import GENERIC_SYSTEM
    from regret.local import run_local, wrap
    box, tools = ModelToolbox(guides=False), generic_tools(guides=False)
    box.facts = gold_facts()

    async def fake(prompt, options):
        assert options.system_prompt == GENERIC_SYSTEM
        assert "mcp__regret__run_model" in options.allowed_tools and "mcp__regret__simulate_homes" not in options.allowed_tools
        got = await wrap(next(t for t in tools if t["name"] == "run_model"), box).handler(EXAMPLE)
        assert not got["is_error"], got
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1,
                            session_id="s", result="verdict", total_cost_usd=0.5)
    answer = asyncio.run(run_local("gold", box, ask=fake, show=lambda *_: None, system=GENERIC_SYSTEM, tools=tools))
    assert answer == "verdict" and box.dollars == 0.5 and len(box.models) == 1


def test_the_report_shows_every_version_of_the_model(capsys):
    from regret.__main__ import report
    box = ModelToolbox()
    box.facts = gold_facts()
    box.run("run_model", EXAMPLE)
    box.run("run_model", {**EXAMPLE, "title": "second version", "luck": [], "steps": [s for s in EXAMPLE["steps"] if s["name"] != "car repair"]})
    report(box)
    shown = capsys.readouterr().out
    assert EXAMPLE["title"] in shown and "second version" in shown and "has no luck" in shown


