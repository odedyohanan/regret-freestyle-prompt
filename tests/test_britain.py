import json

import numpy as np
import pytest

from regret.sim import Admission, Luck, Person, Point, live, month_number, monthly_payment, simulate_admissions
from tests.test_agent import SIM, fact
from regret.tools import Toolbox
from tests.test_sim import flat, life

START = month_number("2020-01")


def quiet(months, n=20):
    """Luck without any luck, so results can be calculated by hand."""
    luck = Luck(n, months, 1)
    luck.job_lost[:], luck.surprise[:] = False, 0
    for name in ("career", "raises", "spending", "saver"):
        getattr(luck, name)[:] = 0
    return luck


def british(**kw):
    rates = [Point(m, r, r, r) for m, r in (("2020-01", 0.02), ("2021-12", 0.02), ("2022-01", 0.06))]
    base = dict(buy="2020-01", price=200_000, rent=flat(800), salary=flat(2_500), mortgage_rate=rates,
                country="GB", fixed_years=2)
    return life(**{**base, **kw})


ME = Person(savings=60_000, area_m2=1, spend_share=0.4, extra_share=0, savings_rate=0, loan_months=300)


def test_new_rate_comes_after_the_fixed_years():
    run = live(british(), ME, quiet(36), START, 36)
    loan = 200_000 - (60_000 - 3 * 1_000)
    first, r = monthly_payment(loan, 0.02, 300), 0.02 / 12
    left = loan * (1 + r) ** 24 - first * ((1 + r) ** 24 - 1) / r
    second, r = monthly_payment(left, 0.06, 276), 0.06 / 12
    end = left * (1 + r) ** 12 - second * ((1 + r) ** 12 - 1) / r
    assert second > first * 1.4
    assert run["repaid"][23] == pytest.approx(1 - left / loan)
    assert run["repaid"][35] == pytest.approx(1 - end / loan)


def test_bank_limit_is_4_5_yearly_incomes_before_tax():
    limit = 4.5 * 12 * 2_500 * 1.25
    down = 57_000
    for extra, bought in ((-1, True), (1, False)):
        run = live(british(price=limit + down + extra), ME, quiet(1), START, 1)
        assert (run["bought_at"] == 0).all() == bought


def test_buying_costs_are_paid_once_from_savings():
    a = live(british(price=50_000), ME, quiet(1), START, 1)["wealth"][-1]
    b = live(british(price=50_000, buying_costs=5_000), ME, quiet(1), START, 1)["wealth"][-1]
    assert a - b == pytest.approx(5_000, abs=30)  # the difference is one month of interest


def test_owner_costs_are_paid_only_while_the_person_owns():
    """By hand: rent for 6 months, then 6 months of fees and repairs. Fees double in month 9."""
    fees = [Point(m, v, v, v) for m, v in (("2020-08", 100), ("2020-09", 200))]
    late = dict(buy="2020-07", price=200_000)
    a, b = (live(british(**late, **kw), ME, quiet(12), START, 12) for kw in ({}, dict(fees=fees, repairs=flat(50))))
    assert (a["bought_at"] == 6).all() and (b["bought_at"] == 6).all()
    assert (a["wealth"][5] == b["wealth"][5]).all()
    assert a["wealth"][-1] - b["wealth"][-1] == pytest.approx(2 * 100 + 4 * 200 + 6 * 50)


def test_extra_payments_stop_at_ten_percent_a_year():
    rich = Person(savings=60_000, area_m2=1, spend_share=0.2, extra_share=1, savings_rate=0, loan_months=300)
    normal = Person(**{**rich.__dict__, "extra_share": 0})
    big = british(price=250_000, salary=flat(8_000))
    fast, slow = (live(big, p, quiet(12), START, 12)["repaid"][-1] for p in (rich, normal))
    assert (0.08 < fast - slow).all() and (fast - slow < 0.10).all()


@pytest.mark.parametrize("country,years", [("GB", 0), ("RU", 2)])
def test_wrong_fixed_years_are_refused(country, years):
    with pytest.raises(ValueError, match="fixed"):
        live(british(country=country, fixed_years=years), ME, quiet(12), START, 12)


def test_average_chance_over_all_applicants_is_the_offer_rate():
    chances = [simulate_admissions(Admission("a", percentile=p, offer_rate=0.2), Admission("b", happened=True), n=20_000)
               ["lives"][0]["chance_admitted"] for p in np.arange(1, 100, 2)]
    assert np.mean(chances) == pytest.approx(0.2, abs=0.01)
    assert chances[-1] > 2 * 0.2 and chances[-1] < 0.95  # great grades help, but nothing is guaranteed


def test_missing_minimum_grade_means_no_place():
    low = Admission("a", percentile=90, offer_rate=0.9, score=120, cutoff=136)
    ok = Admission("b", percentile=90, offer_rate=0.9, score=136, cutoff=136)
    x, y = (v["chance_admitted"] for v in simulate_admissions(low, ok)["lives"])
    assert x == 0 and y > 0.9


def test_tool_call_with_british_rules():
    box = Toolbox()
    for f in (fact("p18", 170_000, unit="GBP"), fact("p20", 200_000, "2020-12", unit="GBP"), fact("rent", 800, unit="GBP"),
              fact("salary", 2_500, unit="GBP"), fact("rate", 0.02, unit="share"), fact("repairs", 60, unit="GBP")):
        box.save_fact(**f)
    call = {**SIM, "country": "GB", "savings": 40_000, "area_m2": 1, "loan_months": 300}
    call["first"], call["second"] = ({**call[k], "fixed_years": 2, "buying_costs": 2_000} for k in ("first", "second"))
    got = box.simulate_homes(**call)
    assert got["country"] == "GB" and got["lives"][0]["chance_bought_home"] > 0.9
    json.dumps(got)
