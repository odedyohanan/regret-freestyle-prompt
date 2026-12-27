"""The hands of the agent. The LLM can only ask for these tools; our code runs them.

Web search and page reading are different: they run on Anthropic's servers, so we only switch them on.
"""
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from . import sim
from .rules import RULES

TEXT, NUMBER, FLAG = {"type": "string"}, {"type": "number"}, {"type": "boolean"}
MAYBE = {"type": ["number", "null"]}
NAMES = {"type": "array", "items": TEXT}
GUIDES = {f.stem: f for f in sorted((Path(__file__).parent / "guides").glob("*.md"))}


def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def tool(name, description, /, **fields):
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**fields)}


HOME_LIFE = obj(label=TEXT, city=TEXT, buy=TEXT, price_m2_facts=NAMES, rent_facts=NAMES,
                salary_facts=NAMES, mortgage_rate_facts=NAMES, refinance=FLAG, fixed_years=NUMBER, buying_costs=NUMBER,
                fees_facts=NAMES, repairs_facts=NAMES)
ADMISSION = obj(label=TEXT, score_fact={"type": ["string", "null"]}, cutoff_fact={"type": ["string", "null"]},
                percentile=MAYBE, competition_fact={"type": ["string", "null"]}, offer_rate_fact={"type": ["string", "null"]}, applications_per_person=NUMBER, happened=FLAG)

TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 8},
    {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 8, "max_content_tokens": 20_000},
    tool("read_guide", "Read our notes about one topic in one country: good data sources and local rules. Read the "
         "matching guide before you search.", name={"type": "string", "enum": list(GUIDES)}),
    tool("ask_user", "Ask the user one short question about their own life. Use it only for things the web cannot know.",
         question=TEXT),
    tool("save_fact", "Save one number before using it in a simulation. low..high is a range you are 90% sure about. "
         "kind: 'source' (this exact number is on the page, or only tax or units were changed; url needed), 'user' (the user "
         "said it), 'guess' (your estimate, also the middle of a range or a mix of sources). In note, say how you got it. "
         "month is YYYY-MM. Write rates as 0.0989, not 9.89. Write salaries after tax, per month.",
         name=TEXT, value=NUMBER, low=NUMBER, high=NUMBER, unit=TEXT, month=TEXT,
         kind={"type": "string", "enum": ["source", "user", "guess"]}, url=TEXT, note=TEXT),
    tool("simulate_homes", "Compare two lives where the person buys a home in different cities or years. "
         "The *_facts fields are lists of saved fact names. Give several dates for each series, from the first "
         "purchase until the end. All money must be in one currency. If the price facts are for the whole home, "
         "use area_m2 = 1. fixed_years: 0 in Russia; in Britain how long each rate is fixed, usually 2 or 5. "
         "buying_costs: tax and fees paid once by this buyer. fees_facts and repairs_facts: costs that only an owner "
         "pays, per month for the whole home. Fees are the service charge, ground rent or repair fund of the building; "
         "use an empty list only if the home has none. Repairs are work inside the home, insurance and property tax; "
         "always give at least a guess.",
         country={"type": "string", "enum": sorted(RULES)},
         first=HOME_LIFE, second=HOME_LIFE, end=TEXT, savings=NUMBER, area_m2=NUMBER, salary_factor=NUMBER,
         spend_share=NUMBER, extra_share=NUMBER, savings_rate=NUMBER, loan_months=NUMBER),
    tool("simulate_admissions", "Compare the chance to enter two universities or years. For EGE years use score_fact "
         "and cutoff_fact. For older exams use percentile (strength among applicants) and competition_fact "
         "(applicants per place). For Britain use percentile and offer_rate_fact (0.2 means 20% got an offer), and also "
         "score_fact and cutoff_fact in UCAS points if there is a minimum grade. Use null for the fields you do not need. Set happened to true for the place "
         "the person really entered: its chance is 1 and it needs no facts.",
         first=ADMISSION, second=ADMISSION),
]


@dataclass(frozen=True)
class Fact:
    name: str
    value: float
    low: float
    high: float
    unit: str
    month: str
    kind: str
    url: str
    note: str


class Toolbox:
    """Runs tools and remembers facts. An error text goes back to the LLM, so it can fix its call."""

    names = ("read_guide", "ask_user", "save_fact", "simulate_homes", "simulate_admissions")
    units_are_checked = False  # here a unit is free text, so it can be wrong. The generic version checks it

    def __init__(self, ask=input, picture: Path | None = None):
        self.ask, self.picture = ask, picture
        self.facts: dict[str, Fact] = {}
        self.pages_seen = ""             # search results and the urls of opened pages: which sources are real
        self.pages_text = ""             # everything the web tools showed, to check quotes
        self.results: list[dict] = []
        self.dollars = 0.0

    def run(self, name: str, args: dict) -> dict:
        if name not in self.names:
            raise ValueError(f"unknown tool: {name}")
        return getattr(self, name)(**args)

    def read_guide(self, name):
        if name not in GUIDES:
            raise ValueError(f"no guide '{name}'. Guides: {list(GUIDES)}")
        text = GUIDES[name].read_text(encoding="utf-8")
        self.pages_seen += text  # links in our own notes can be used as sources
        return {"guide": text}

    def ask_user(self, question):
        return {"answer": self.ask(f"\n? {question}\n> ")}

    def save_fact(self, **fields):
        fact = Fact(**fields)
        if not fact.low <= fact.value <= fact.high:
            raise ValueError("need low <= value <= high")
        sim.month_number(fact.month)
        if fact.kind == "source" and fact.url not in self.pages_seen:
            raise ValueError("this url was not in your search results. Copy the full url exactly, find another page, or use kind 'guess'")
        if fact.kind == "source" and not fact.url.startswith("http"):
            raise ValueError("kind 'source' needs a full url")
        money = self.units_are_checked and re.match(r"[A-Z]{3}\b", fact.unit)  # "rates_line" in GBP is a tax on shops
        if re.search("rate|ставк|offer", fact.name.lower()) and fact.high > 1 and not money:
            raise ValueError("write rates as a share: 9.89% is 0.0989")
        self.facts[fact.name] = fact
        return {"saved": fact.name}

    def fact(self, name) -> Fact:
        if name not in self.facts:
            raise ValueError(f"no saved fact '{name}'. Saved: {sorted(self.facts)}")
        return self.facts[name]

    def series(self, names, unit_seen: set | None = None):
        facts = [self.fact(n) for n in names]
        if unit_seen is not None:
            unit_seen.update(f.unit for f in facts)
        return [sim.Point(f.month, f.value, f.low, f.high) for f in facts]

    def simulate_homes(self, first, second, end, loan_months, country, **person):
        lives, units = [], {"price": set(), "rent": set(), "salary": set(), "fees": set(), "repairs": set()}
        for x in (first, second):
            lives.append(sim.HomeLife(
                x["label"], x["city"], x["buy"], self.series(x["price_m2_facts"], units["price"]),
                self.series(x["rent_facts"], units["rent"]), self.series(x["salary_facts"], units["salary"]),
                self.series(x["mortgage_rate_facts"]), x["refinance"], country, x["fixed_years"], x["buying_costs"],
                self.series(x["fees_facts"], units["fees"]), self.series(x["repairs_facts"], units["repairs"])))
        for x in lives:
            if x.buying_costs < 0 or x.fixed_years < 0 or 0 < x.fixed_years < 1:
                raise ValueError("buying_costs must be 0 or more, fixed_years must be 0 or at least 1")
            if not x.repairs:
                raise ValueError(f"{x.label}: repairs_facts is empty, but every owner pays for repairs. Save at least a guess")
        for kind, seen in units.items():
            if kind != "price" and any(re.search("year|annual|год", u.lower()) for u in seen):
                raise ValueError(f"{kind} facts must be per month, got {sorted(seen)}. Divide by 12")
            if len(seen) > 1:
                raise ValueError(f"{kind} facts use different units: {sorted(seen)}. Convert them to one unit")
        who = sim.Person(loan_months=int(loan_months), **person)
        for name, low, high in (("spend_share", 0.05, 0.95), ("extra_share", 0, 1), ("salary_factor", 0.1, 20),
                                ("savings_rate", 0, 0.5), ("loan_months", 12, 480), ("area_m2", 1, 1000),
                                ("savings", 0, float("inf"))):
            if not low <= getattr(who, name) <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        result = sim.simulate_homes(*lives, who, end)
        if self.picture:
            from .plot import draw_lives
            self.picture.parent.mkdir(exist_ok=True)
            draw_lives(result, self.picture)
        del result["paths"]  # thousands of numbers: useful for the picture, useless for the LLM
        result.update(type="homes", country=country, person=asdict(who), what_matters=sim.what_matters(*lives, who, end))
        self.results.append(result)
        return result

    def simulate_admissions(self, first, second):
        def one(x):
            value = lambda key: self.fact(x[key]) if x[key] else None
            error = lambda f: (f.high - f.low) / (2 * 1.645) if f else 0
            score, cutoff, competition = value("score_fact"), value("cutoff_fact"), value("competition_fact")
            rate = value("offer_rate_fact")
            return sim.Admission(x["label"], score and score.value, error(score), cutoff and cutoff.value, error(cutoff),
                                 x["percentile"], competition and competition.value, x["applications_per_person"], rate and rate.value, error(rate), x["happened"])
        result = {"type": "admissions", **sim.simulate_admissions(one(first), one(second))}
        self.results.append(result)
        return result
