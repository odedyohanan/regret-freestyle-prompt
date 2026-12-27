"""How buying a home works in each country. The simulator stays the same, only these numbers change.

These are simple versions of real life. To add a country, add one more Rules(...) and a text
file for the agent in guides/.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    min_down_payment: float           # share of the price
    max_payment_share: float | None   # the bank refuses if the payment is a bigger part of income after tax
    max_loan_to_income: float | None  # the bank refuses if the loan is bigger than this many yearly incomes before tax
    gross_from_net: float             # income before tax / income after tax, for a normal salary
    rate_is_fixed_for: str            # "whole loan", or "some years" and then a new rate comes
    early_repay_per_year: float       # the biggest extra payment, as a share of the loan (1 = no limit)


RULES = {
    "RU": Rules(min_down_payment=0.15, max_payment_share=0.5, max_loan_to_income=None, gross_from_net=1 / 0.87,
                rate_is_fixed_for="whole loan", early_repay_per_year=1.0),
    # 4.5 is a common limit, not a law for each person: some banks give more. 1.25 is a guess for a middle salary.
    # Paying more than 10% a year early usually costs a fee during the fixed years, so people stop there.
    "GB": Rules(min_down_payment=0.10, max_payment_share=None, max_loan_to_income=4.5, gross_from_net=1.25,
                rate_is_fixed_for="some years", early_repay_per_year=0.10),
}
