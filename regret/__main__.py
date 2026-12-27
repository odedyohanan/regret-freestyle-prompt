"""uv run python -m regret "Эх, надо было брать квартиру в Питере в 2018-м!" """
import asyncio
import contextlib
import json
import sys
import time
from pathlib import Path

import anthropic

from .agent import run_agent
from .generic import DOLLARS, GENERIC_SYSTEM, ModelToolbox, generic_tools, local_reviewer
from .local import run_local
from .many import MOST, ask_many, summary, typical
from .pages import ON_PAGE
from .team import TeamToolbox, team_system, team_tools
from .tools import Toolbox


def report(toolbox: Toolbox) -> None:
    """Code prints these numbers, not the LLM, so they cannot be changed on the way."""
    if toolbox.results:
        result = toolbox.results[-1]
        # The generic agent often runs several versions, and its verdict can use any of them. So show them all.
        for one in toolbox.results if result.get("type") == "model" else [result]:
            print(f"\n--- Numbers from the simulation {one.get('title', '')} ---")
            for life in one["lives"]:
                print(life["label"])
                for key, value in life.items():
                    if key != "label":
                        print(f"   {key}: {value}")
            for key in ("first_minus_second_5_50_95", "chance_first_life_richer", "chance_only_first", "chance_only_second"):
                if key in one:
                    print(f"{key}: {one[key]}")
        print("\n--- Our own guesses, without a source ---")
        for line in result.get("our_guesses", []):
            print(f"   {line}")
        for line in result.get("warnings", []):
            print(f"   warning: {line}")
        for review in getattr(toolbox, "reviews", []):
            print("\n--- What the second LLM said about the first model ---")
            print(review)
        for point, a in sorted(getattr(toolbox, "review_answers", {}).items()):
            print(f"   answer to point {point}: {a['answer'].replace('_', ' ')} ({', '.join(a['parts']) or 'nothing'}). {a['why']}")
        if getattr(toolbox, "open_points", None):
            print(f"   warning: the agent did not answer these points: {toolbox.open_points}")
    if getattr(toolbox, "rounds", None):
        print(f"\nWorkers in each round: {toolbox.rounds}, about ${toolbox.worker_dollars:.2f}")
    if getattr(toolbox, "skipped", None):
        print("\n--- Important guesses that no worker checked, and why ---")
        for name, why in toolbox.skipped.items():
            print(f"   {name}: {why}")
    if hasattr(toolbox, "owed") and (toolbox.owed() or toolbox.models and toolbox.old_numbers()):
        print(f"\nwarning: the boss did not finish its work. Not checked: {toolbox.owed()}, "
              f"changed after the last run: {toolbox.old_numbers()}")
    checks = getattr(toolbox, "checks", {})
    if checks:
        good = sum(c["check"] == ON_PAGE for c in checks.values())
        print(f"\nSources: code saw the number on the page for {good} of {len(checks)}. The other pages could not be read.")
    print("\n--- Facts used ---")
    for f in toolbox.facts.values():
        print(f"[{f.kind}] {f.name} ({f.month}): {f.value:g} {f.unit}, range {f.low:g}..{f.high:g} {f.url}")
        if f.note:
            print(f"      {f.note}")
        if f.name in checks:
            print(f"      {checks[f.name]['check']}: {checks[f.name]['number']}")


def repeat(regret: str, times: int, folder: Path) -> None:
    """Several independent runs of the generic agent, then one comparison."""
    folder.mkdir(parents=True)
    print(f"{times} full runs. Each one can use up to ${DOLLARS:.2f} of your plan, and a review costs about $0.30 more.")

    async def one(number, prompt, ask, frame):
        spent, verdict, error = [], "", ""

        def show(line):
            print(f"[run {number}] {line}", flush=True)
        box = ModelToolbox(ask=ask, picture=folder / f"run-{number}.png", reviewer=local_reviewer(show, spent), frame=frame)
        if frame:
            prompt += f"\n\nFor run_model use exactly these values, so we can compare: {json.dumps(frame, ensure_ascii=False)}"
        try:
            verdict = await run_local(prompt, box, max_turns=100, max_dollars=DOLLARS, log=folder / f"run-{number}.jsonl",
                                      show=show, system=GENERIC_SYSTEM, tools=generic_tools())
        except Exception as problem:  # one bad run must not stop the others
            error = f"{type(problem).__name__}: {problem}"
            show(f"stopped: {error}")
        run = {"regret": regret, "verdict": verdict, "error": error, "dollars": round(box.dollars + sum(spent), 2), "models": box.models,
               "reviews": box.reviews, "review_answers": box.review_answers, "checks": box.checks, "results": box.results}
        (folder / f"run-{number}.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        with (folder / f"run-{number}.txt").open("w", encoding="utf-8") as file, contextlib.redirect_stdout(file):
            print(verdict or error)
            report(box)
        return run

    runs = asyncio.run(ask_many(regret, times, one))
    middle = typical(runs)
    if middle or runs[0]["verdict"]:
        print(f"\n--- One full answer (run {runs.index(middle or runs[0]) + 1}) ---\n{(middle or runs[0])['verdict']}")
    print("\n" + summary(runs))
    print(f"\nAll runs cost about ${sum(r['dollars'] for r in runs):.2f}. Numbers, facts and reviews of each run are in {folder}")


def main() -> None:
    args, times = sys.argv[1:], 1
    if "--times" in args:
        i = args.index("--times")
        number = args[i + 1] if i + 1 < len(args) else ""
        if not number.isdigit() or not 2 <= int(number) <= MOST:
            sys.exit(f"--times needs a number from 2 to {MOST}")
        times = int(number)
        del args[i:i + 2]
        if "--generic" not in args or "--team" in args or "--api" in args:
            sys.exit("--times works only together with --generic for now.")
    words = [w for w in args if w not in ("--api", "--generic", "--team")]
    regret = " ".join(words) or input("What do you regret? / О чём жалеете?\n> ")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if times > 1:
        return repeat(regret, times, Path("runs") / f"{stamp}-times-{times}")
    picture, team = Path("runs") / f"{stamp}.png", "--team" in sys.argv
    generic = team or "--generic" in sys.argv
    if generic and "--api" in sys.argv:
        sys.exit("--generic and --team work only with the local Claude for now.")
    log = Path("runs") / f"{stamp}.jsonl"
    if team:
        toolbox = TeamToolbox(picture=picture, reviewer=local_reviewer(), log=log)
    else:
        toolbox = ModelToolbox(picture=picture, reviewer=local_reviewer()) if generic else Toolbox(picture=picture)
    try:
        if "--api" in sys.argv:
            client = anthropic.Anthropic()
            if not (client.api_key or client.auth_token or client.credentials):
                sys.exit("No API access. Run `ant auth login` or set ANTHROPIC_API_KEY, or run without --api.")
            print("\n" + run_agent(regret, toolbox, client=client, log=log))
        elif generic:
            print("\n" + asyncio.run(run_local(regret, toolbox, max_turns=100, max_dollars=DOLLARS, log=log,
                                               system=team_system() if team else GENERIC_SYSTEM,
                                               tools=team_tools() if team else generic_tools())))
        else:
            print("\n" + asyncio.run(run_local(regret, toolbox, log=log)))
    finally:
        if toolbox.facts:
            report(toolbox)
        if log.exists():
            print(f"\nEvery step is saved in {log}")


if __name__ == "__main__":
    main()
