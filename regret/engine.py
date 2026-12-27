"""A small engine that runs a life described as data. It knows nothing about homes, banks or countries.

sim.py knows what a mortgage is. This file does not: the LLM writes the rules as a description (see EXAMPLE), and
the engine checks and runs it. The checks are possible because the language is small:

- Money can only MOVE between accounts, or come from and go to "world". So it cannot appear from nowhere,
  and every flow from the world has a name that we can print.
- Every number is a saved fact with a unit. Formulas may contain only 0, 1 and 2, so there are no hidden constants.
- Units are checked: a yearly rate cannot be used as a monthly one, and roubles cannot be added to dollars.
- Both lives use the same rules and the same luck. Only inputs can differ. So equal inputs always give zero difference.
"""
import ast
from zlib import crc32

import numpy as np

from .sim import chance, month_number

EXAMPLE = {
    "title": "Buy gold every month, or keep the money in the bank",
    "currency": "USD", "start": "2018-01", "end": "2024-12", "labels": ["gold", "bank"],
    "inputs": [
        {"name": "gold_price", "first": ["gold_2018", "gold_2021", "gold_2024"],
         "second": ["gold_2018", "gold_2021", "gold_2024"]},
        {"name": "saved", "first": ["saved_per_month"], "second": ["saved_per_month"]},
        {"name": "bank_rate", "first": ["bank_rate"], "second": ["bank_rate"]},
        {"name": "repair_cost", "first": ["repair_cost"], "second": ["repair_cost"]}],
    "dates": [{"name": "buy_from", "first": "2018-01", "second": None}],
    "luck": [{"name": "car_breaks", "kind": "event", "fact": "car_breaks_per_year"}],
    "accounts": [{"name": "cash", "kind": "money", "start": "0", "price": None},
                 {"name": "gold", "kind": "thing", "start": "0", "price": "gold_price"}],
    "values": [{"name": "spare", "unit": "USD", "start": "0"}],
    "steps": [
        {"name": "saving", "when": None, "do": "move", "source": "world", "target": "cash", "amount": "saved * month"},
        {"name": "bank interest", "when": "cash > 0", "do": "move", "source": "world", "target": "cash",
         "amount": "cash * bank_rate * month"},
        {"name": "car repair", "when": "car_breaks", "do": "move", "source": "cash", "target": "world",
         "amount": "repair_cost"},
        {"name": "count spare money", "when": None, "do": "set", "source": None, "target": "spare",
         "amount": "max(cash, 0)"},
        {"name": "buy gold", "when": "now >= buy_from", "do": "trade", "source": "cash", "target": "gold",
         "amount": "spare / gold_price"}],
    "outcomes": [{"name": "has some cash at the end", "test": "cash > 0"}],
}

# --- Units ---------------------------------------------------------------------------------------------------------
# A unit is a dictionary: GBP/month is {"GBP": 1, "month": -1}. {} is a plain number. None fits everything (zero).

PLAIN = {"share", "number", "1"}
IN_MONTHS = {"month": 1, "year": 12}


def parse_unit(text: str) -> tuple[dict, float]:
    """'1/year' -> ({'month': -1}, 1/12). Inside the engine all time is in months."""
    unit, factor, sign = {}, 1.0, 1
    for part in split_unit(text):
        if part in "*/":
            sign = 1 if part == "*" else -1
        elif part in PLAIN:
            continue
        elif part in IN_MONTHS:
            factor *= IN_MONTHS[part] ** sign
            unit = combine(unit, {"month": 1}, sign)
        else:
            unit = combine(unit, {part: 1}, sign)
    return unit, factor


def split_unit(text: str) -> list[str]:
    parts = text.replace("*", " * ").replace("/", " / ").split()
    words, signs = parts[::2], parts[1::2]
    if len(parts) % 2 == 0 or not all(w.isidentifier() or w == "1" for w in words) or not set(signs) <= {"*", "/"}:
        raise ValueError(f"cannot read the unit '{text}'. Good units: GBP, GBP/month, RUB/m2, USD/BTC, 1/year, year, "
                         "home, share (from 0 to 1), number")
    return parts


def combine(a, b, sign):
    if a is None or b is None:
        return None
    out = {k: a.get(k, 0) + sign * b.get(k, 0) for k in {*a, *b}}
    return {k: v for k, v in out.items() if v}


def same(a, b, where):
    if a is None or b is None:
        return b if a is None else a
    if a != b:
        raise ValueError(f"units do not match in '{where}': {show_unit(a)} and {show_unit(b)}")
    return a


def show_unit(unit) -> str:
    if not unit:
        return "a plain number"
    return " * ".join(k if v == 1 else f"{k}^{v}" for k, v in sorted(unit.items(), key=lambda kv: -kv[1]))


# --- Formulas ------------------------------------------------------------------------------------------------------

def annuity(amount, rate, time):
    """Equal payments that bring a loan to zero."""
    r = np.maximum(rate, 1e-9)
    return amount * r / (1 - (1 + r) ** -np.maximum(time, 1))


def every(now, period, since):
    period = np.maximum(np.round(period), 1)
    age = np.where(np.isfinite(since), now - since, -1)
    return (age > 0) & (np.mod(age, period) == 0)


MATH = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Pow: np.power}
TESTS = {ast.Lt: np.less, ast.LtE: np.less_equal, ast.Gt: np.greater, ast.GtE: np.greater_equal,
         ast.Eq: np.equal, ast.NotEq: np.not_equal}


def formula(text: str, units: dict):
    """Turn a formula into (function, unit). Only the things listed here are allowed, so it is safe to run."""
    if len(text) > 600:
        raise ValueError("a formula is too long. Split it into several steps")
    try:
        tree = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as error:
        raise ValueError(f"cannot read the formula '{text}'") from error

    def build(node):
        if isinstance(node, ast.Constant):
            if type(node.value) is not int or node.value not in (0, 1, 2):
                raise ValueError(f"the number {node.value} in '{text}' has no source. Save it as a fact and add an input "
                                 "(only 0, 1 and 2 are allowed in formulas)")
            value = node.value
            return (lambda env: value), (None if value == 0 else {})
        if isinstance(node, ast.Name):
            if node.id not in units:
                raise ValueError(f"unknown name '{node.id}' in '{text}'. Known: {sorted(units)}")
            return (lambda env, name=node.id: env[name]), units[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in MATH:
            (f, a), (g, b), op = build(node.left), build(node.right), MATH[type(node.op)]
            if isinstance(node.op, ast.Pow):
                same(a, {}, text), same(b, {}, text)
                unit = {}
            elif isinstance(node.op, (ast.Add, ast.Sub)):
                unit = same(a, b, text)
            else:
                unit = combine(a, b, 1 if isinstance(node.op, ast.Mult) else -1)
            return (lambda env: op(f(env), g(env))), unit
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.Not)):
            f, a = build(node.operand)
            if isinstance(node.op, ast.USub):
                return (lambda env: -1 * f(env)), a
            same(a, {}, text)
            return (lambda env: np.logical_not(f(env))), {}
        if isinstance(node, ast.BoolOp):
            parts = [build(v) for v in node.values]
            for _, unit in parts:
                same(unit, {}, text)
            join = np.logical_and if isinstance(node.op, ast.And) else np.logical_or
            return (lambda env: join.reduce(np.broadcast_arrays(*(f(env) for f, _ in parts)))), {}
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in TESTS:
            (f, a), (g, b), op = build(node.left), build(node.comparators[0]), TESTS[type(node.ops[0])]
            same(a, b, text)
            return (lambda env: op(f(env), g(env))), {}
        if isinstance(node, ast.IfExp):
            (c, unit), (f, a), (g, b) = build(node.test), build(node.body), build(node.orelse)
            same(unit, {}, text)
            return (lambda env: np.where(c(env), f(env), g(env))), same(a, b, text)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return call(node.func.id, [build(a) for a in node.args])
        raise ValueError(f"'{ast.unparse(node)}' is not allowed in '{text}'. Allowed: + - * / **, comparisons, and, or, not, "
                         "a if test else b, min, max, annuity(amount, rate, time), every(period, since)")

    def call(name, args):
        run, unit = [f for f, _ in args], [u for _, u in args]
        if name in ("min", "max") and len(args) >= 2:
            both = None
            for u in unit:
                both = same(both, u, text)
            join = np.minimum if name == "min" else np.maximum

            def fold(env):
                out = run[0](env)
                for f in run[1:]:
                    out = join(out, f(env))
                return out
            return fold, both
        if name == "annuity" and len(args) == 3:
            same(unit[1], {"month": -1}, text), same(unit[2], {"month": 1}, text)
            return (lambda env: annuity(*(f(env) for f in run))), combine(unit[0], {"month": 1}, -1)
        if name == "every" and len(args) == 2:
            same(unit[0], {"month": 1}, text), same(unit[1], {"month": 1}, text)
            return (lambda env: every(env["now"], *(f(env) for f in run))), {}
        raise ValueError(f"unknown function '{name}' with {len(args)} arguments in '{text}'")

    return build(tree)


# --- From facts to numbers -----------------------------------------------------------------------------------------

def unit_of(facts, where):
    units = [parse_unit(f.unit)[0] for f in facts]
    for u in units[1:]:
        same(units[0], u, where)
    return units[0]


def spread(facts, z):
    """How far one simulated person is from the best value. low and high are the 5% and 95% points, also when the
    range is not symmetric. Prices spread by "times" (never below zero), shares and signed numbers by "plus"."""
    times = all(f.low > 0 and parse_unit(f.unit)[0] for f in facts) or all(f.low > 0 and f.unit == "number" for f in facts)
    if times:
        up, down = np.mean([np.log(f.high / f.value) for f in facts]), np.mean([np.log(f.value / f.low) for f in facts])
        return "times", np.exp(np.where(z > 0, up, down) / 1.645 * z)
    up, down = np.mean([f.high - f.value for f in facts]), np.mean([f.value - f.low for f in facts])
    return "plus", np.where(z > 0, up, down) / 1.645 * z


def resolve(facts, z, first, months):
    """One row per month. One fact is a constant. Several facts are joined month by month."""
    facts = sorted(facts, key=lambda f: month_number(f.month))
    at, values = [month_number(f.month) - first for f in facts], [f.value for f in facts]
    how, by = spread(facts, z)
    t = np.arange(months)
    line = np.exp(np.interp(t, at, np.log(values))) if how == "times" else np.interp(t, at, values)
    line = np.clip(line, min(values), max(values))  # exp(log(3)) is a bit more than 3, and "tried < 3" gave a fourth try
    out = line[:, None] * by if how == "times" else line[:, None] + by
    if any(f.unit == "share" for f in facts):
        out = np.clip(out, 0, 1)
    return out * parse_unit(facts[0].unit)[1]


# --- The model -----------------------------------------------------------------------------------------------------

class Model:
    """Reads a description, checks it, and runs both lives. facts: name -> Fact (see tools.py)."""

    def __init__(self, description: dict, facts: dict):
        self.d, self.facts = description, facts
        d = description
        self.first = month_number(d["start"])
        self.months = month_number(d["end"]) - self.first + 1
        if not 12 <= self.months <= 1200:
            raise ValueError("the model must run between 1 and 100 years")
        if len(d["labels"]) != 2 or len(set(d["labels"])) != 2:
            raise ValueError("labels: give two different names, for the first and the second life")
        if not 1 <= len(d["steps"]) <= 80:
            raise ValueError("a model needs from 1 to 80 steps")
        self.money = parse_unit(d["currency"])[0]
        self.warnings: list[str] = []
        self.units = {"now": {"month": 1}, "month": {"month": 1}, "year": {"month": 1}}
        self._read_inputs()
        self._read_accounts()
        self._read_steps()
        self._look_for_strange_things()

    def _add(self, name, unit):
        if not name.isidentifier() or name in ("world", "min", "max", "annuity", "every", "if", "else", "and", "or", "not"):
            raise ValueError(f"bad name '{name}': use letters, digits and _")
        if name in self.units:
            raise ValueError(f"the name '{name}' is used twice")
        self.units[name] = unit

    def _facts(self, names, where):
        missing = [n for n in names if n not in self.facts]
        if missing or not names:
            raise ValueError(f"{where}: no saved fact {missing or ''}. Saved: {sorted(self.facts)}")
        return [self.facts[n] for n in names]

    def _read_inputs(self):
        for x in self.d["inputs"]:
            a, b = (self._facts(x[k], x["name"]) for k in ("first", "second"))
            if set(x["first"]) != set(x["second"]) and set(x["first"]) & set(x["second"]):
                raise ValueError(f"{x['name']}: the two lives share only some facts. Use the same list for both lives (the "
                                 "engine picks the right month), or completely different facts")
            self._add(x["name"], same(unit_of(a, x["name"]), unit_of(b, x["name"]), x["name"]))
            for life, facts in zip(self.d["labels"], (a, b)):
                last = max(month_number(f.month) for f in facts)
                if len(facts) > 1 and last < self.first + self.months - 24:
                    self.warnings.append(f"{x['name']} ({life}) has no fact for the last 2 years, so it stays flat there")
        for x in self.d["dates"]:
            self._add(x["name"], {"month": 1})
        for x in self.d["luck"]:
            unit = unit_of(self._facts([x["fact"]], x["name"]), x["name"])
            if x["kind"] == "event":
                same(unit, {"month": -1}, f"{x['name']}: the chance of an event must be per year, unit 1/year")
                unit = {}
            elif x["kind"] != "draw":
                raise ValueError("luck kind must be 'event' or 'draw'")
            self._add(x["name"], unit)

    def _read_accounts(self):
        self.kinds, self.price, self.start = {}, {}, {}
        for x in self.d["accounts"]:
            kind, unit = x["kind"], self.money
            if kind == "thing":
                names = {i["name"] for i in self.d["inputs"]}
                if x["price"] not in names:
                    raise ValueError(f"the thing '{x['name']}' needs a price: the name of an input")
                unit = combine(self.money, self.units[x["price"]], -1)
                self.price[x["name"]] = x["price"]
                series = next(i for i in self.d["inputs"] if i["name"] == x["price"])
                if min(len(series["first"]), len(series["second"])) < 2:
                    self.warnings.append(f"the price of {x['name']} has only one fact, so it never changes")
            elif kind not in ("money", "debt"):
                raise ValueError("account kind must be 'money', 'debt' or 'thing'")
            self._start(x, unit)
            self.kinds[x["name"]] = kind
        if "money" not in self.kinds.values():
            raise ValueError("the model needs at least one account of kind 'money'")
        for x in self.d["values"]:
            self._start(x, parse_unit(x["unit"])[0])

    def _start(self, x, unit):
        f, got = formula(x["start"], self.units)
        same(got, unit, f"start of {x['name']}")
        self._add(x["name"], unit)
        self.start[x["name"]] = f

    def _read_steps(self):
        self.steps, names = [], set()
        for x in self.d["steps"]:
            where = f"step '{x['name']}'"
            if x["name"] in names:
                raise ValueError(f"{where}: two steps have this name")
            names.add(x["name"])
            when = None
            if x["when"]:
                when, unit = formula(x["when"], self.units)
                same(unit, {}, f"{where}, when")
            amount, unit = formula(x["amount"], self.units)
            source, target, do = x["source"], x["target"], x["do"]
            if do == "set":
                if target not in self.start or target in self.kinds:
                    raise ValueError(f"{where}: 'set' works only for values. Accounts change by 'move' or 'trade', "
                                     "so that money cannot appear from nowhere")
                same(unit, self.units[target], where)
            elif do == "move":
                for side in (source, target):
                    if side != "world" and self.kinds.get(side) not in ("money", "debt"):
                        raise ValueError(f"{where}: 'move' needs money or debt accounts, or 'world', not '{side}'")
                if source == target:
                    raise ValueError(f"{where}: source and target are the same")
                same(unit, self.money, where)
            elif do == "trade":
                if self.kinds.get(target) != "thing" or self.kinds.get(source) != "money":
                    raise ValueError(f"{where}: 'trade' needs a thing as target and a money account as source")
                same(unit, self.units[target], where)
            else:
                raise ValueError(f"{where}: do must be 'set', 'move' or 'trade'")
            self.steps.append((x["name"], when, do, source, target, amount))
        self.outcomes = []
        for x in self.d["outcomes"]:
            f, unit = formula(x["test"], self.units)
            same(unit, {}, x["name"])
            self.outcomes.append((x["name"], f))

    def _look_for_strange_things(self):
        if not self.d["luck"]:
            self.warnings.append("the model has no luck (job loss, big unplanned costs), so the chances look too sure")
        texts = [s[k] or "" for s in self.d["steps"] for k in ("when", "amount")]
        texts += [x["start"] for x in self.d["accounts"] + self.d["values"]] + [x["test"] for x in self.d["outcomes"]]
        used = {n.id for t in texts if t for n in ast.walk(ast.parse(t.strip(), mode="eval")) if isinstance(n, ast.Name)}
        used |= set(self.price.values())
        for kind in ("inputs", "dates", "luck"):
            for x in self.d[kind]:
                if x["name"] not in used:
                    self.warnings.append(f"{x['name']} is never used by any step")

    # --- Running ---

    def _numbers(self, side, n, seed, fixed, change):
        """All inputs of one life. The same facts always get the same luck, so both lives share it."""
        env = {}
        for x in self.d["inputs"]:
            names = x[side]
            key = "input" + "|".join(sorted(names))
            z = np.random.default_rng([seed, crc32(key.encode())]).normal(0, 1, n)
            if x["name"] in fixed:
                z = np.full(n, float(fixed[x["name"]]))
            env[x["name"]] = resolve([self.facts[f] for f in names], z, self.first, self.months)
            if change:
                env[x["name"]] = change(side, x, env[x["name"]])
        for x in self.d["luck"]:
            fact, rng = self.facts[x["fact"]], np.random.default_rng([seed, crc32(("luck" + x["name"]).encode())])
            if x["kind"] == "event":
                env[x["name"]] = rng.random((self.months, n)) < fact.value * parse_unit(fact.unit)[1]
            else:
                how, by = spread([fact], rng.normal(0, 1, (self.months, n)))
                env[x["name"]] = (fact.value * by if how == "times" else fact.value + by) * parse_unit(fact.unit)[1]
        return env

    def live(self, side: str, n: int, seed: int = 1, fixed: dict | None = None, change=None) -> dict:
        rows = self._numbers(side, n, seed, fixed or {}, change)
        env = {"month": 1.0, "year": 12.0, "now": 0.0}
        for x in self.d["dates"]:
            env[x["name"]] = float(month_number(x[side]) - self.first) if x[side] else np.inf
        everyone = np.ones(n, bool)
        wealth, debt = np.zeros((self.months, n)), np.zeros((self.months, n))
        flows = {s[0]: np.zeros(self.months) for s in self.steps if s[2] != "set"}
        world = {s[0]: np.zeros(n) for s in self.steps if s[2] == "move" and "world" in s[3:5]}
        broke = np.zeros(n, bool)

        def worth():
            return sum(env[a] * (env[self.price[a]] if k == "thing" else -1 if k == "debt" else 1)
                       for a, k in self.kinds.items())

        with np.errstate(all="ignore"):
            for t in range(self.months):
                env["now"] = float(t)
                env.update({name: row[t] for name, row in rows.items()})
                if t == 0:
                    for name, f in self.start.items():
                        env[name] = np.broadcast_to(np.asarray(f(env), float), n).copy()
                        if not np.isfinite(env[name]).all() and name in self.kinds:
                            raise ValueError(f"the start of {name} is not a number")
                    begin = worth()
                for name, when, do, source, target, amount in self.steps:
                    who = everyone if when is None else np.broadcast_to(np.asarray(when(env), bool), n)
                    if not who.any():
                        continue
                    x = np.where(who, np.asarray(amount(env), float), 0)
                    place = f"step '{name}' in month {t + 1}"
                    if np.isnan(x).any() or (do != "set" and np.isinf(x).any()):
                        raise ValueError(f"{place}: the amount is not a number. Is something divided by zero?")
                    if do == "set":
                        env[target] = np.where(who, x, env[target])
                        continue
                    if do == "move" and x.min() < -0.005:
                        raise ValueError(f"{place}: the amount is negative ({x.min():.2f}). Use max(..., 0) or swap the sides")
                    if do == "trade":
                        paid = x * env[self.price[target]]
                        env[source], env[target] = env[source] - paid, env[target] + x
                    else:
                        paid = np.maximum(x, 0)
                        for account, sign in ((source, -1), (target, 1)):
                            if account != "world":
                                env[account] = env[account] + paid * (-sign if self.kinds[account] == "debt" else sign)
                    flows[name][t] = paid.mean()
                    if name in world:
                        world[name] += paid * (1 if source == "world" else -1)
                    for account in (source, target):
                        if self.kinds.get(account) in ("debt", "thing") and env[account].min() < -0.01:
                            raise ValueError(f"{place}: '{account}' goes below zero ({env[account].min():.2f}). "
                                             "Use min(...) so nobody pays back or sells more than there is")
                wealth[t] = worth()
                debt[t] = sum((env[a] for a, k in self.kinds.items() if k == "debt"), np.zeros(n))
                broke |= sum(env[a] for a, k in self.kinds.items() if k == "money") < -0.01
            tests = {name: np.broadcast_to(np.asarray(f(env), bool), n) for name, f in self.outcomes}
        return {"wealth": wealth, "debt": debt, "flows": flows, "world": world, "broke": broke, "tests": tests,
                "begin": begin}

    def run(self, n: int = 10_000, seed: int = 1, fixed: dict | None = None) -> dict:
        runs = [self.live(side, n, seed, fixed) for side in ("first", "second")]
        if not np.allclose(runs[0]["begin"], runs[1]["begin"], rtol=1e-6, atol=0.01):
            raise ValueError("the two lives do not start with the same wealth. Start them equal, and let the steps "
                             "make the difference")
        gap = runs[0]["wealth"][-1] - runs[1]["wealth"][-1]
        lives = []
        for label, r in zip(self.d["labels"], runs):
            lives.append({"label": label, "chances": {name: chance(mask) for name, mask in r["tests"].items()},
                          "chance_ran_out_of_cash": chance(r["broke"]), "wealth_5_50_95": three(r["wealth"][-1]),
                          "average_total_from_world": {k: nice(v.mean()) for k, v in r["world"].items()}})
        return {"type": "model", "title": self.d["title"], "end": self.d["end"], "lives": lives, "first_minus_second_5_50_95": three(gap),
                "chance_first_life_richer": chance(gap > 0), "warnings": self.warnings,
                "our_guesses": [f"{f.name} = {f.value:g} {f.unit} ({f.low:g}..{f.high:g}): {f.note}"
                                for f in self.used_facts() if f.kind == "guess"],
                "paths": {"first_month": self.first, "wealth": [r["wealth"] for r in runs]}}

    def used_facts(self):
        names = [n for x in self.d["inputs"] for k in ("first", "second") for n in x[k]] + [x["fact"] for x in self.d["luck"]]
        return [self.facts[n] for n in dict.fromkeys(names)]

    def what_matters(self, n: int = 1_000, top: int = 5) -> list[dict]:
        """Put one uncertain input at the low end, then at the high end, and see how the answer moves."""
        rows = []
        for x in self.d["inputs"]:
            facts = [self.facts[f] for k in ("first", "second") for f in x[k]]
            if all(f.low == f.high for f in facts):
                continue
            got = [self.run(n, fixed={x["name"]: z}) for z in (-1.645, 1.645)]
            rows.append({"input": x["name"], "median_first_minus_second": [g["first_minus_second_5_50_95"][1] for g in got],
                         "chance_first_life_richer": [g["chance_first_life_richer"] for g in got]})
        return sorted(rows, key=lambda r: -abs(np.subtract(*r["median_first_minus_second"])))[:top]


def nice(x) -> float:
    """Three digits are enough: 143,218 -> 143,000."""
    return float(f"{float(x):.3g}")


def three(x) -> list[float]:
    return [nice(v) for v in np.percentile(x, [5, 50, 95])]
