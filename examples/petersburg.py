"""«Эх, надо было брать квартиру в Питере в 2018-м, а не в 2020-м!»

Runs without an LLM and without a key:  uv run python -m examples.petersburg

Real numbers, checked on 2026-12-24:
- Price per m2, resale flats, asking prices at the end of each year: BN.ru
  https://www.bn.ru/gazeta/articles/262721/ and https://www.bn.ru/analytics/ (November 2026)
  2021-2025 are missing there, so the line between 2020 and 2026 is only a straight guess.
- Mortgage rates for Petersburg: Bank of Russia, file 02_13_Rates_mortgage.xlsx
  https://www.cbr.ru/statistics/bank_sector/mortgage/
- Average salary: Rosstat numbers republished by https://roschart.ru (2025: Petrostat), minus 13% tax.
  Seen only in search results. The site and Petrostat differ by about 2%.
- Rent of studios and one-room flats: BN.ru, July 2018 and December 2020. Also seen only in search results.
Guesses: everything about the person, and rent after 2020.
"""
from pathlib import Path

from regret.plot import draw_lives
from regret.sim import HomeLife, Person, Point, simulate_homes, what_matters


def points(rows: dict, spread: float) -> list[Point]:
    return [Point(m, v, v * (1 - spread), v * (1 + spread)) for m, v in rows.items()]


PRICE = points({"2018-12": 114_047, "2019-12": 127_662, "2020-12": 149_973, "2026-11": 230_453}, 0.08)
RENT = points({"2018-07": 20_426, "2020-12": 22_900, "2026-11": 40_000}, 0.12)
SALARY = points({"2018-07": 60_421 * 0.87, "2020-07": 68_667 * 0.87, "2022-07": 86_630 * 0.87,
                 "2025-07": 121_475 * 0.87}, 0.20)
# The average rate after 2020 includes cheap state programs for new buildings.
# They were not open for refinancing an old flat, so the rates stop at 2020.
RATE = points({"2019-01": 0.0989, "2019-12": 0.0888, "2020-12": 0.0738}, 0.0)

EARLY = HomeLife("Купил в 2018", "Петербург", "2018-12", PRICE, RENT, SALARY, RATE, refinance=True)
LATE = HomeLife("Купил в 2020", "Петербург", "2020-12", PRICE, RENT, SALARY, RATE)
ME = Person(savings=1_500_000, area_m2=40, salary_factor=1.3, spend_share=0.45, extra_share=0.5)
END = "2026-11"

if __name__ == "__main__":
    result = simulate_homes(EARLY, LATE, ME, END)
    for life in result["lives"]:
        print(life["label"])
        for key, value in life.items():
            if key != "label":
                print(f"   {key}: {value}")
    print("first minus second, roubles (5%, middle, 95%):", result["first_minus_second_5_50_95"])
    print("chance that the first life is richer:", result["chance_first_life_richer"])
    print("\nWhich guesses matter most:")
    for row in what_matters(EARLY, LATE, ME, END):
        print("  ", row)
    Path("runs").mkdir(exist_ok=True)
    draw_lives(result, "runs/petersburg.png", title="Капитал / Net worth, ₽")
    print("\nPicture: runs/petersburg.png")
