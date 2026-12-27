"""The math. No LLM here, so every line can be tested.

Two rules shape this file:
1. History is known. Prices, rates and average salaries follow the facts we found.
   Only personal things are random: raises, job loss, spending, small surprises.
2. Both lives share the same luck. If you lose your job in March 2021 in life A,
   you lose it in life B too. Otherwise random noise hides the real difference.
"""
from dataclasses import dataclass, replace
from statistics import NormalDist
from zlib import crc32

import numpy as np

from .rules import RULES

# Our own guesses. Nobody gave us these numbers, so every result carries them and the report prints them.
HOME_GUESSES = {
    "cushion_months": (3, "months of living costs that people keep before they pay extra on the loan"),
    "job_loss_per_year": (0.05, "chance to lose the job in a year"),
    "months_without_job": ((2, 6), "shortest and longest search for a new job"),
    "income_without_job": (0.2, "share of the salary that still comes in"),
    "surprise_per_year": (0.25, "chance of a big unplanned cost in a year, about one month of living costs"),
    "raise_spread": (0.01, "how much yearly raises differ between people"),
    "spending_spread": (0.04, "how much the living share of income differs between people"),
    "early_repay_spread": (0.15, "how much the habit to repay early differs between people"),
    "refinance_markup": (0.01, "refinancing costs more than the average new loan"),
}
ADMISSION_GUESSES = {
    "exam_luck": (0.2, "share of an old-style exam result that is luck of the day"),
    "grades_weight": (0.4, "how much grades decide when people choose the students"),
}
HOME = {name: value for name, (value, _) in HOME_GUESSES.items()}
ADMIT = {name: value for name, (value, _) in ADMISSION_GUESSES.items()}


def explain(guesses: dict) -> list[str]:
    return [f"{name} = {value}: {why}" for name, (value, why) in guesses.items()]


@dataclass(frozen=True)
class Point:
    """One known number at one moment. low..high is a 90% range."""
    month: str  # "2018-12"
    value: float
    low: float
    high: float


@dataclass(frozen=True)
class HomeLife:
    label: str
    city: str
    buy: str                   # "2018-12"
    price_m2: list[Point]
    rent: list[Point]          # per month
    salary: list[Point]        # average in the city, per month, after tax
    mortgage_rate: list[Point] # 0.0989 means 9.89%
    refinance: bool = False
    country: str = "RU"        # a key in rules.py
    fixed_years: float = 0     # Britain: after so many years the loan gets the new market rate
    buying_costs: float = 0    # tax, lawyer and so on, paid once from savings
    # Costs that only an owner has, per month for the whole home. A tenant pays them inside the rent.
    fees: tuple[Point, ...] | list[Point] = ()     # service charge, ground rent, major-repair fund
    repairs: tuple[Point, ...] | list[Point] = ()  # boiler, roof, insurance, property tax


@dataclass(frozen=True)
class Person:
    savings: float             # at the start, when both lives still look the same
    area_m2: float             # 1 if the prices are for the whole home
    salary_factor: float = 1.0 # 1.3 means 30% above the city average
    spend_share: float = 0.5   # share of income for living, without housing
    extra_share: float = 0.5   # share of free money used to repay the loan early
    savings_rate: float = 0.06 # yearly interest on savings
    loan_months: int = 216


def month_number(text: str) -> int:
    year, month = text.split("-")
    if not 1 <= int(month) <= 12:
        raise ValueError(f"bad month: {text}, expected YYYY-MM")
    return int(year) * 12 + int(month) - 1


def monthly_payment(loan, yearly_rate, months):
    """The normal mortgage formula, with equal payments."""
    r = np.maximum(np.asarray(yearly_rate, dtype=float) / 12, 1e-9)
    return loan * r / (1 - (1 + r) ** -np.asarray(months, dtype=float))


class Luck:
    """All random draws, made once and then used in every life."""

    def __init__(self, n: int, months: int, seed: int):
        rng = np.random.default_rng(seed)
        self.n, self.seed = n, seed
        self.career = rng.normal(0, 1, n)
        self.raises = rng.normal(0, HOME["raise_spread"], n)  # yearly, against the city average
        self.spending = rng.normal(0, HOME["spending_spread"], n)
        self.saver = rng.normal(0, HOME["early_repay_spread"], n)
        self.job_lost = rng.random((months, n)) < HOME["job_loss_per_year"] / 12
        self.job_gap = rng.integers(HOME["months_without_job"][0], HOME["months_without_job"][1] + 1, (months, n))
        self.surprise = (rng.random((months, n)) < HOME["surprise_per_year"] / 12) * rng.lognormal(0, 0.6, (months, n))

    def shared(self, name: str):
        """Same name, same draw. A price error for one city hits both lives equally."""
        return np.random.default_rng([self.seed, crc32(name.encode())]).normal(0, 1, self.n)


def path(points: list[Point], first: int, months: int):
    """Join known points month by month. Outside the known range the value stays flat."""
    if not points:
        raise ValueError("a series needs at least one point")
    points = sorted(points, key=lambda p: month_number(p.month))
    for p in points:
        if not 0 < p.low <= p.value <= p.high:
            raise ValueError(f"need 0 < low <= value <= high, got {p}")
    x = [month_number(p.month) - first for p in points]
    return np.exp(np.interp(np.arange(months), x, np.log([p.value for p in points])))


def uncertain(points: list[Point], z):
    """Turn the average 90% range into one multiplier for each simulated person."""
    sigma = np.mean([np.log(p.high / p.low) / (2 * 1.645) for p in points])
    return np.exp(sigma * z)


def owner_costs(life: HomeLife, luck: Luck, first: int, months: int):
    """Fees plus repairs for each month and person. An empty series costs nothing."""
    total = np.zeros((months, luck.n))
    for name, points in (("fees", life.fees), ("repairs", life.repairs)):
        if points:
            total += path(points, first, months)[:, None] * uncertain(points, luck.shared(name + life.city))
    return total


def live(life: HomeLife, person: Person, luck: Luck, first: int, months: int) -> dict:
    """Live one life, month by month, for all simulated people at once."""
    n, rules = luck.n, RULES[life.country]
    if (life.fixed_years > 0) != (rules.rate_is_fixed_for == "some years"):
        raise ValueError(f"{life.country}: the rate is fixed for the {rules.rate_is_fixed_for}, "
                         f"so fixed_years cannot be {life.fixed_years}")
    price = path(life.price_m2, first, months)[:, None] * person.area_m2 \
        * uncertain(life.price_m2, luck.shared("price" + life.city))
    rent = path(life.rent, first, months)[:, None] * uncertain(life.rent, luck.shared("rent" + life.city))
    upkeep = owner_costs(life, luck, first, months)
    years = np.arange(months)[:, None] / 12
    salary = path(life.salary, first, months)[:, None] * person.salary_factor \
        * uncertain(life.salary, luck.career) * (1 + luck.raises) ** years
    rate = path(life.mortgage_rate, first, months)
    spend_share = np.clip(person.spend_share + luck.spending, 0.15, 0.95)
    extra_share = np.clip(person.extra_share + luck.saver, 0, 1) if person.extra_share > 0 else np.zeros(n)

    cash = np.full(n, float(person.savings))
    owns = np.zeros(n, bool)
    refinanced = np.zeros(n, bool)
    loan, balance, my_rate, payment = (np.zeros(n) for _ in range(4))
    ends = np.zeros(n)
    no_job = np.zeros(n, int)
    bought_at = np.full(n, months)
    broke = np.zeros(n, bool)
    buy = month_number(life.buy) - first
    wealth, repaid = np.zeros((months, n)), np.zeros((months, n))

    for t in range(months):
        no_job = np.maximum(no_job - 1, 0)
        no_job = np.where((no_job == 0) & luck.job_lost[t], luck.job_gap[t], no_job)
        working = no_job == 0
        living = salary[t] * spend_share

        if t >= buy:  # try to buy, and try again next month if the bank says no
            down = np.clip(cash - life.buying_costs - HOME["cushion_months"] * living, 0, price[t])
            need = price[t] - down
            offer = monthly_payment(need, rate[t], person.loan_months)
            bank = down >= rules.min_down_payment * price[t]
            if rules.max_payment_share:
                bank &= offer <= rules.max_payment_share * salary[t]
            if rules.max_loan_to_income:
                bank &= need <= rules.max_loan_to_income * 12 * salary[t] * rules.gross_from_net
            yes = ~owns & working & bank
            cash = np.where(yes, cash - down - life.buying_costs, cash)
            loan, balance = np.where(yes, need, loan), np.where(yes, need, balance)
            my_rate, payment = np.where(yes, rate[t], my_rate), np.where(yes, offer, payment)
            ends = np.where(yes, t + person.loan_months, ends)
            bought_at = np.where(yes, t, bought_at)
            owns |= yes

        if life.refinance:  # once, when the new rate is at least 1 point better
            new_rate = rate[t] + HOME["refinance_markup"]
            yes = owns & ~refinanced & (balance > 0) & (my_rate - new_rate >= 0.01)
            payment = np.where(yes, monthly_payment(balance, new_rate, np.maximum(ends - t, 1)), payment)
            my_rate = np.where(yes, new_rate, my_rate)
            refinanced |= yes

        if life.fixed_years:  # the fixed years are over: new rate, new payment, better or worse
            age = t - bought_at
            yes = owns & (age > 0) & (age % round(life.fixed_years * 12) == 0) & (balance > 0)
            my_rate = np.where(yes, rate[t], my_rate)
            payment = np.where(yes, monthly_payment(balance, rate[t], np.maximum(ends - t, 1)), payment)

        interest = balance * my_rate / 12
        pay = np.minimum(payment, balance + interest)
        balance = balance + interest - pay
        income = salary[t] * np.where(working, 1.0, HOME["income_without_job"])
        free = income - living - luck.surprise[t] * living - np.where(owns, pay + upkeep[t], rent[t])
        cash = cash * (1 + np.where(cash > 0, person.savings_rate / 12, 0)) + free

        can_pay = np.maximum(np.minimum(free, cash - HOME["cushion_months"] * living), 0)
        extra = np.where(owns, np.minimum(can_pay * extra_share, balance * min(rules.early_repay_per_year / 12, 1)
                                          if rules.early_repay_per_year < 1 else balance), 0)
        cash, balance = cash - extra, balance - extra
        broke |= cash < 0
        wealth[t] = cash + np.where(owns, price[t] - balance, 0)
        repaid[t] = np.where(owns, 1 - balance / np.maximum(loan, 1), 0)

    return {"wealth": wealth, "repaid": repaid, "bought_at": bought_at, "broke": broke, "buy": buy}


def simulate_homes(a: HomeLife, b: HomeLife, person: Person, end: str, n: int = 10_000, seed: int = 1) -> dict:
    first = min(month_number(a.buy), month_number(b.buy))
    months = month_number(end) - first + 1
    if months < 12 or max(month_number(a.buy), month_number(b.buy)) >= first + months:
        raise ValueError("the end must be after both purchases and at least one year after the first")
    luck = Luck(n, months, seed)
    runs = [live(x, person, luck, first, months) for x in (a, b)]
    gap = runs[0]["wealth"][-1] - runs[1]["wealth"][-1]
    out = {"lives": [], "end": end, "paths": {"first_month": first, "wealth": [r["wealth"] for r in runs]}}
    for life, r in zip((a, b), runs):
        share = r["repaid"][-1]
        out["lives"].append({
            "label": life.label,
            "chance_repaid_at_least": {k: chance(share >= v - 1e-9) for k, v in
                                       {"a third": 1 / 3, "half": 0.5, "all": 1.0}.items()},
            "chance_bought_home": chance(r["bought_at"] < months),
            "chance_bank_first_said_no": chance(r["bought_at"] > r["buy"]),
            "chance_ran_out_of_cash": chance(r["broke"]),
            "wealth_5_50_95": percentiles(r["wealth"][-1]),
        })
    out["first_minus_second_5_50_95"] = percentiles(gap)
    out["chance_first_life_richer"] = chance(gap > 0)
    out["our_guesses"] = explain(HOME_GUESSES) + [f"rules of {c}: {RULES[c]}" for c in sorted({a.country, b.country})]
    out["our_guesses"] += [f"{x.label}: the owner pays no {name}, because nobody gave a number"
                           for x in (a, b) for name in ("fees", "repairs") if not getattr(x, name)]
    return out


def what_matters(a, b, person: Person, end: str, n: int = 2_000) -> list[dict]:
    """Change one personal guess at a time. A big change means: ask the user about it."""
    rows = []
    for name, low, high in (("salary_factor", person.salary_factor * 0.8, person.salary_factor * 1.2),
                            ("savings", person.savings * 0.7, person.savings * 1.3),
                            ("spend_share", max(person.spend_share - 0.1, 0.15), min(person.spend_share + 0.1, 0.95)),
                            ("extra_share", max(person.extra_share - 0.25, 0), min(person.extra_share + 0.25, 1))):
        got = [simulate_homes(a, b, replace(person, **{name: v}), end, n) for v in (low, high)]
        half = [g["lives"][0]["chance_repaid_at_least"]["half"] for g in got]
        rows.append({"guess": name, "tried": [round(low, 2), round(high, 2)],
                     "chance_first_life_repaid_half": half,
                     "median_first_minus_second": [g["first_minus_second_5_50_95"][1] for g in got]})
    return sorted(rows, key=lambda r: -abs(np.subtract(*r["chance_first_life_repaid_half"])))


@dataclass(frozen=True)
class Admission:
    """One application. Three ways to describe it:
    1. score + cutoff: exams decide everything (Russia with EGE).
    2. percentile + applicants_per_place: old-style exams.
    3. percentile + offer_rate: people decide, and grades are only a part of it (Britain).
       Add score + cutoff if there is a minimum grade: then both must be fine.
    """
    label: str
    score: float | None = None
    score_error: float = 0      # 0 if you know your real score
    cutoff: float | None = None
    cutoff_error: float = 0     # 0 if the real cutoff of that year is known
    percentile: float | None = None            # 80 = stronger than 80% of the applicants
    applicants_per_place: float | None = None
    applications_per_person: float = 1         # people apply to many places
    offer_rate: float | None = None            # 0.2 = 20% of the applicants got an offer
    offer_rate_error: float = 0
    happened: bool = False                     # the person really got in, so there is nothing to guess


def simulate_admissions(a: Admission, b: Admission, n: int = 50_000, seed: int = 1) -> dict:
    rng = np.random.default_rng(seed)
    exam_day = rng.normal(0, 1, n)  # the same exam day in both lives
    wins = []
    for x in (a, b):
        other = np.random.default_rng([seed, crc32(x.label.encode())]).normal(0, 1, n)
        if x.happened:
            wins.append(np.ones(n, bool))
        elif x.offer_rate is not None and x.percentile is not None:
            wins.append(offer(x, other, np.random.default_rng([seed, crc32((x.label + "rate").encode())]).normal(0, 1, n))
                        & (passes(x, exam_day, other) if x.score is not None and x.cutoff is not None else True))
        elif x.score is not None and x.cutoff is not None:
            wins.append(passes(x, exam_day, other))
        elif x.percentile is not None and x.applicants_per_place is not None:
            if not 0 < x.percentile < 100 or x.applicants_per_place <= 0 or x.applications_per_person < 1:
                raise ValueError("need 0 < percentile < 100, applicants_per_place > 0, applications_per_person >= 1")
            # 10 people per place is really 2 if everyone applies to 5 programs.
            real = max(x.applicants_per_place / x.applications_per_person, 1.0)
            bar = NormalDist().inv_cdf(1 - 1 / real) if real > 1 else -np.inf
            luck = ADMIT["exam_luck"]  # the rest is skill (as variance)
            result = (1 - luck) ** 0.5 * NormalDist().inv_cdf(x.percentile / 100) + luck ** 0.5 * exam_day
            wins.append(result >= bar)
        else:
            raise ValueError(f"{x.label}: give score and cutoff, or percentile with applicants_per_place or offer_rate")
    return {"lives": [{"label": x.label, "chance_admitted": chance(w)} for x, w in zip((a, b), wins)],
            "chance_only_first": chance(wins[0] & ~wins[1]), "chance_only_second": chance(wins[1] & ~wins[0]),
            "our_guesses": explain(ADMISSION_GUESSES)}


def passes(x: Admission, exam_day, other):
    return x.score + x.score_error * exam_day >= x.cutoff + x.cutoff_error * other


def offer(x: Admission, other, rate_noise):
    """Grades are only a part of the decision (grades_weight). The rest is essay, interview and luck."""
    if not 0 < x.percentile < 100 or not 0 < x.offer_rate <= 1:
        raise ValueError("need 0 < percentile < 100 and 0 < offer_rate <= 1")
    rate = np.clip(x.offer_rate + x.offer_rate_error * rate_noise, 0.001, 0.999)
    grid = np.linspace(0.001, 0.999, 999)
    bar = np.interp(1 - rate, grid, [NormalDist().inv_cdf(p) for p in grid])
    weight = ADMIT["grades_weight"]
    result = weight ** 0.5 * NormalDist().inv_cdf(x.percentile / 100) + (1 - weight) ** 0.5 * other
    return result >= bar


def chance(mask) -> float:
    return round(float(np.mean(mask)), 3)


def percentiles(x) -> list[int]:
    return [int(round(v, -3)) for v in np.percentile(x, [5, 50, 95])]
