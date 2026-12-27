"""Ask the same regret several times and show how different the answers are. Experts call this an ensemble.

10,000 simulated lives show the luck inside one model. But the LLM writes another model each time, and one run hides that.

    uv run python -m regret --generic --times 3 "..."     # real runs, each one costs as much as a single run
    uv run python -m regret.many runs/a.json runs/b.json  # compare saved runs, free

What the runs share: the answers of the user, and the frame of the question (labels, currency, first and last month).
What they do not share: the numbers and the rules. If a run could see the model of another run, it would copy it,
and "all runs agree" would mean nothing.
"""
import asyncio
import json
import sys
from pathlib import Path
from statistics import median
from threading import Lock

FRAME = ("labels", "currency", "start", "end")  # the question, not the answer
MOST = 5            # runs in one command: they cost real money
ALMOST_EQUAL = 0.05 # two lives are almost equal if the gap is below 5% of the richer one
STABLE = 0.05       # the chance is stable if all runs are within 5 points


class Answers:
    """Asks the user only once. The next runs get the old answers in their prompt."""

    def __init__(self, ask=input):
        self.ask, self.known, self.one = ask, [], Lock()

    def __call__(self, question):
        with self.one:  # two runs at the same time must not fight for the keyboard
            answer = self.ask(question)
            self.known.append((question.strip().removeprefix("?").removesuffix(">").strip(), answer))
            return answer

    def prompt(self, regret: str) -> str:
        if not self.known:
            return regret
        lines = "\n".join(f"- {q}\n  Answer: {a}" for q, a in self.known)
        return f"{regret}\n\nI already answered these questions. Ask me only if something important is still missing:\n{lines}"


def frame_of(run: dict) -> dict:
    return {k: run["models"][-1]["description"][k] for k in FRAME}


async def ask_many(regret: str, times: int, run_one, ask=input, show=print) -> list[dict]:
    """run_one(number, prompt, ask, frame) makes one full run and returns {"models", "results", "verdict", "error", "dollars"}.

    The first run goes alone: it asks the user and decides the frame. Then the others run at the same time.
    """
    answers, runs, frame = Answers(ask), [], None
    while len(runs) < times and not frame:  # usually once; again only if a run ended without any model
        runs.append(await run_one(len(runs) + 1, answers.prompt(regret), answers, None))
        if runs[-1]["models"]:
            frame = frame_of(runs[-1])
        elif not runs[-1]["error"]:
            show("The agent did not make a model, so there is nothing to repeat.")  # for example an honest refusal
            return runs
    prompt, done = answers.prompt(regret), len(runs)
    return runs + list(await asyncio.gather(*(run_one(n, prompt, answers, frame) for n in range(done + 1, times + 1))))


def money(x: float) -> str:
    return f"{x:,.0f}"


def summary(runs: list[dict]) -> str:
    """Code writes this text, not an LLM. It uses the last model of each run that has a verdict."""
    numbered = [(n, r) for n, r in enumerate(runs, 1) if r.get("results") and not r.get("error")]
    good = [r for _, r in numbered]
    lines = [f"--- The same regret {len(runs)} times ---"]
    if len(good) < len(runs):
        lines.append(f"{len(runs) - len(good)} of {len(runs)} runs did not finish. They are not counted.")
    if len(good) < 2:
        return "\n".join(lines + ["We need at least 2 finished runs to compare."])
    last = [r["results"][-1] for r in good]
    frames = [frame_of(r) for r in good]
    names = [life["label"] for life in last[0]["lives"]]
    if any(f["currency"] != frames[0]["currency"] for f in frames):
        return "\n".join(lines + ["The runs use different currencies, so we cannot compare them."])
    if any(f != frames[0] for f in frames):
        lines.append("warning: the runs use different names or months. We compare the first life with the first, the second with "
                     "the second. Check that they mean the same:")
        lines += [f"   {f['labels'][0]} / {f['labels'][1]}, {f['start']} to {f['end']}" for f in frames]

    rows, winners = [], []
    for one in last:
        a, b = (life["wealth_5_50_95"][1] for life in one["lives"])
        gap, chance = one["first_minus_second_5_50_95"][1], one["chance_first_life_richer"]
        winners.append("almost equal" if abs(gap) < ALMOST_EQUAL * max(abs(a), abs(b)) else names[gap < 0])
        rows.append((money(a), money(b), money(gap), f"{chance:.0%}", next((w["input"] for w in one["what_matters"]), "-")))
    head = (names[0], names[1], "difference", f"{names[0]} richer in", "matters most")
    wide = [max(len(r[i]) for r in [head, *rows]) for i in range(5)]
    lines += ["", f"Money at the end, middle case, {frames[0]['currency']}:"]
    lines += [f"   {str(n):>5}  " + "  ".join(x.rjust(w) for x, w in zip(r, wide)) for n, r in [("run", head), *zip([n for n, _ in numbered], rows)]]

    gaps = [abs(one["first_minus_second_5_50_95"][1]) for one in last]
    chances = [one["chance_first_life_richer"] for one in last]
    lines.append("")
    if len(set(winners)) == 1 and winners[0] != "almost equal":
        lines.append(f"In the middle case '{winners[0]}' is richer in all {len(good)} models, by {money(min(gaps))} to {money(max(gaps))}.")
    elif len(set(winners)) == 1:
        lines.append(f"The two lives are almost equal in all {len(good)} models.")
    else:
        lines.append("The models do not agree: " + ", ".join(f"{w} {winners.count(w)}" for w in dict.fromkeys(winners)) +
                     ". Do not trust a single run here.")
    lines.append(f"'{names[0]}' is richer in {min(chances):.0%} to {max(chances):.0%} of the simulated lives, it depends on the model.")
    if max(chances) - min(chances) > STABLE:
        lines.append("So the exact chance is not stable. Trust the direction more than the number.")
    lines.append(f"{len(good)} models are few: one more run can be outside this range. And the same LLM wrote all of them, so they "
                 "can share the same mistake.")
    return "\n".join(lines)


def typical(runs: list[dict]) -> dict | None:
    """The run in the middle, to show one full answer."""
    good = [r for r in runs if r.get("results") and not r.get("error")]
    chance = lambda r: r["results"][-1]["chance_first_life_richer"]
    return min(good, key=lambda r: abs(chance(r) - median(map(chance, good)))) if good else None


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    print(summary([json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:]]))
