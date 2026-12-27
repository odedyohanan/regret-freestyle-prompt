import numpy as np
import pytest

from regret.sim import (Admission, HomeLife, Luck, Person, Point, live, month_number, monthly_payment, path,
                        simulate_admissions, simulate_homes)


def flat(v, month="2018-01"):
    return [Point(month, v, v, v)]


def life(label="a", buy="2018-01", price=100_000, **kw):
    base = dict(city="X", rent=flat(20_000), salary=flat(100_000), mortgage_rate=flat(0.12), refinance=False)
    return HomeLife(label, buy=buy, price_m2=flat(price), **{**base, **kw})


ME = Person(savings=2_000_000, area_m2=40, spend_share=0.3, extra_share=0.0, loan_months=240)


def test_mortgage_formula_matches_the_textbook_value():
    assert monthly_payment(1_000_000, 0.12, 240) == pytest.approx(11_010.86, abs=0.01)


def test_loan_without_extra_payments_follows_the_schedule():
    luck = Luck(500, 60, 1)
    run = live(life(), ME, luck, month_number("2018-01"), 60)
    bought = run["bought_at"] == 0
    assert bought.mean() > 0.9
    r, n, k = 0.01, 240, 60
    expected = 1 - ((1 + r) ** n - (1 + r) ** k) / ((1 + r) ** n - 1)
    assert run["repaid"][-1][bought] == pytest.approx(expected, abs=1e-6)


def test_same_life_twice_gives_exactly_zero_difference():
    got = simulate_homes(life("a"), life("b"), ME, "2024-01", n=500)
    assert got["first_minus_second_5_50_95"] == [0, 0, 0] and got["chance_first_life_richer"] == 0


def test_swapping_lives_flips_the_sign():
    a, b = life("a", price=80_000), life("b", price=100_000)
    x = simulate_homes(a, b, ME, "2024-01", n=500)["first_minus_second_5_50_95"]
    y = simulate_homes(b, a, ME, "2024-01", n=500)["first_minus_second_5_50_95"]
    assert x == [-v for v in reversed(y)]


def test_money_is_not_created():
    """No interest, no growth: final wealth = savings + income - spending - rent."""
    luck = Luck(50, 13, 1)
    luck.job_lost[:], luck.surprise[:] = False, 0
    for name in ("career", "raises", "spending", "saver"):
        getattr(luck, name)[:] = 0
    me = Person(savings=5_000_000, area_m2=40, spend_share=0.3, savings_rate=0)
    run = live(life(buy="2018-06"), me, luck, month_number("2018-01"), 13)
    expected = 5_000_000 + 13 * 70_000 - 5 * 20_000  # rent for 5 months, then no loan is needed
    assert run["wealth"][-1] == pytest.approx(expected)


def test_bank_refuses_when_income_is_too_low():
    got = simulate_homes(life("a", salary=flat(30_000)), life("b"), ME, "2020-01", n=300)
    assert got["lives"][0]["chance_bought_home"] < 0.05


def test_known_points_are_kept_and_outside_is_flat():
    got = path([Point("2018-03", 100, 90, 110), Point("2018-05", 400, 390, 410)], month_number("2018-01"), 6)
    assert got == pytest.approx([100, 100, 100, 200, 400, 400])


def test_known_score_and_known_cutoff_is_yes_or_no():
    got = simulate_admissions(Admission("yes", score=270, cutoff=270), Admission("no", score=269, cutoff=270))
    assert [x["chance_admitted"] for x in got["lives"]] == [1, 0]


def test_competition_is_softer_when_people_apply_to_many_places():
    hard = Admission("hard", percentile=80, applicants_per_place=10)
    soft = Admission("soft", percentile=80, applicants_per_place=10, applications_per_person=5)
    h, s = (x["chance_admitted"] for x in simulate_admissions(hard, soft)["lives"])
    # By hand: bar is z(0.9)=1.2816, skill sqrt(.8)*0.8416=0.7528, noise 0.4472 -> P(Z > 1.182) = 0.119
    assert h == pytest.approx(0.119, abs=0.006)
    assert s == pytest.approx(0.954, abs=0.006)


@pytest.mark.parametrize("bad", ["2018-13", "2018-00"])
def test_bad_month(bad):
    with pytest.raises(ValueError):
        month_number(bad)
