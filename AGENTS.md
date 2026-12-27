# Guide for coding agents

Read `PROGRESS.md` first: it says where we are, what is next and what is not decided.
`README.md` is the lesson for the user. Do not repeat its content here.

## Writing style

- Explain what you build and why: the project is also a lesson about agents.
- Use plain sentences in chat, docs and comments: short, common words. Explain each technical name the first time.
- Propose tools, articles and options when they help. Say which one you recommend and why.

## Commands

```bash
uv run pytest                            # offline and free, about 10 seconds
uv run python -m examples.petersburg     # simulator with real numbers, no LLM, free
uv run python -m regret "..."            # real run through local Claude, uses your Claude plan
uv run python -m regret --api "..."      # real run through the API, needs a key
uv run python -m regret --generic "..."  # real run, the LLM writes the rules itself
uv run python -m regret --generic --times 3 "..."  # 3 real runs and a comparison, about $10
uv run python -m regret.many a.json b.json          # compare saved runs, free
uv run python -m regret --team "..."     # real run, generic with a boss and small workers (team.py)
uv run python -m examples.manchester     # old and generic engine side by side, free
uv run python -m experiments.three_regrets cafe  # real run, about $2: smoking, abroad or cafe. With --team: workers
uv run python -m examples.many_regrets   # seven very different regrets on the generic engine, invented numbers, free
uv run python -m experiments.find_the_rule run 1   # real run of the 5e test. "read" is free, "review 5" tests only the reviewer
uv run python -m experiments.stop_hook   # tiny real run, less than 1 cent: does Claude Code obey our stop hook?
```

A real run costs about $0.50-1 of usage, a generic one $2-4. Ask before you start one.
It asks questions with `input()`. To run it without a keyboard, call `run_local` with `Toolbox(ask=your_function)`.

## Map

| File | Job |
|---|---|
| `regret/sim.py` | all the math: `live()` is one life month by month, `simulate_homes`, `simulate_admissions`, `what_matters` |
| `regret/rules.py` | how buying a home works in each country |
| `regret/tools.py` | tool descriptions for the LLM (`TOOLS`) and the code that runs and checks them (`Toolbox`) |
| `regret/agent.py` | `SYSTEM` prompt (used by both versions) and the loop written by hand |
| `regret/local.py` | the same agent on the Claude Agent SDK, the default |
| `regret/__main__.py` | command line, prints the final numbers and facts |
| `regret/guides/*.md` | country knowledge for the LLM, opened with `read_guide` |
| `regret/engine.py` | generic engine: checks units and money, runs a description. Knows nothing about homes |
| `regret/generic.py` | generic agent: prompt, `run_model` tool, reviewer (second LLM), `ModelToolbox`: checks each source on its page (`look_at_page`), asks for an answer to each review point (`answer_review`), `unfinished()` = what the agent must do before the end (called by the stop hook in `local.py`) |
| `regret/many.py` | the same regret several times: shares the user's answers and the frame, `summary()` compares the last models |
| `regret/team.py` | boss and workers: `TeamToolbox` (which guesses matter, rounds, limits), `WorkerBox` (checks a report), `missing()` (adds the worker rules to `unfinished()`) |
| `regret/pages.py` | downloads a page without an LLM and looks for a number on it. Only public addresses |
| `examples/manchester.py` | the British mortgage written as a description, the best example of the language |
| `examples/many_regrets.py` | what the language of the engine can describe |
| `experiments/find_the_rule.py` | 5e: does the agent find the rate change without a hint? Results in `runs/find-the-rule/` |
| `experiments/three_regrets.py` | real runs far from homes: smoking, moving abroad, cafe. Has the rules we expected |
| `regret/plot.py` | picture of the lives |
| `tests/test_checks.py` | the source check and the review rule |
| `tests/test_agent.py` | a local fake server replaces the LLM; also has helpers `fact`, `SIM` used by other tests |
| `runs/` | logs (`.jsonl`, one step per line) and pictures |

## Rules of this project

- The LLM proposes, the code checks. If a rule matters, check it in `Toolbox`, not only in the prompt.
- A new number needs a source or must be called a guess where the user can see it. Do not add hidden constants.
- Both lives must use the same `Luck`. History is not random.
- Test new math with a case calculated by hand, not with a copied output.
- After a change in `sim.py`, `examples.petersburg` must give the same result, unless the change is meant to move it:
  half repaid 0.802 for 2018 and 0.464 for 2020.
- After a real run, check in the log that the numbers are really in the pages. The verdict can sound right and be wrong.

- `examples.manchester` must stay close on both engines (`test_engine.py` checks 3%).
- `engine.py` must not learn about homes or banks. New knowledge goes into a description or a guide.
- Do not put a hint about fixed mortgage periods into `GENERIC_SYSTEM`, `HOW_TO`, `REVIEWER` or the answers of the
  experiment. A test checks some words. The answers of the old Manchester run had such a hint.

## Privacy: this is a public repository

- Never write personal details, a user name, an email or an absolute path into a file or a commit. Use paths relative to the project.
- Commit with a GitHub noreply address. Check `git config user.email` before a commit. Commit and push only when asked.
- `runs/` is not uploaded (`.gitignore`). `write_log` hides the home folder, because Claude Code writes full paths of saved PDFs.
- Only one demo is in the repository: `examples/petersburg.py`. The other examples, `experiments/` and `tests/test_demos.py`
  are local only. Files in the repository must not need them.

## Things that cost us time

- Ranges: low and high are the 5% and 95% points, also when they are not symmetric. Shares spread by "plus".

- Changing a tool's fields: update `HOME_LIFE` or `ADMISSION`, the `Toolbox` method and `SIM` in `tests/test_agent.py`.
  All fields are required, because the tools are strict. Use null for "not needed".
- The word "fixed" is forbidden in generic tools too (a hint for 5e, a test checks it). So `answer_review` says "changed".
- Rates are shares: 0.0989, not 9.89. Months are "YYYY-MM". Salaries are after tax, per month.
- Owner costs (`fees_facts`, `repairs_facts`) are per month for the whole home. Sources give them per year: divide by 12.
  `repairs_facts` cannot be empty, the `Toolbox` refuses it. `examples.manchester` has them, `examples.petersburg` does not.
- The local WebFetch does not mark "403" as an error. `local.py` checks the text.
- In `local.py`, do not return inside the message loop. The SDK must close by itself first.
- Rosstat and MSU pages block scripts. bn.ru, cbr.ru, Land Registry and Bank of England work.
- Model names and API fields change often. Check the current documentation, do not write them from memory.

## Before you finish

1. Run the tests.
2. Update `PROGRESS.md`: "Where we are", the plan, known problems, and a new log entry.
3. If files or commands changed, update this file. If the user can learn from it, update `README.md`.
