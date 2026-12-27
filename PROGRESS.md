# Progress

How we use this file: read "Where we are" first. At the end of each work session, update it, tick the plan,
and add one entry on top of the log. Write new decisions with the reason. Keep old log entries.

## Goal

1. A tool that takes a regret ("I should have moved to X in 2018"), finds real numbers, simulates both lives
   and answers with chances.
2. Show how to build agentic systems. This is equally important.
3. (new, 2026-12-25) As generic as possible, and other people can run it on their own laptops.

## Where we are (2026-12-25)

**Working:** housing and university regrets for Russia and Britain, through the local Claude Code sign-in.
**New:** the generic version (`--generic`). The LLM writes the rules, `engine.py` checks and runs them, a second LLM
reviews them. 157 offline tests pass. It had one real run (5e), and it found the British rate rule in its first model.

**Next step:** the first real run of `--generic --times 3`, about $10; ask before starting. It is built and tested without
an LLM (`regret/many.py`). A regret that is not the cafe is better, because we already know the cafe.
**The way to version 1:** 1. ask several times and show the range (built);
2. 3 or 4 more runs of 5e instead of 9; 3. prepare the public repository: shorter README, a real run from a clean copy.
The one-agent version with its checks now works from start to end (second run below, $3.55).
Workers (`--team`) stay as a learning example. We do not improve them now, because they changed the answer very little.
After that 5e, the real test: one run is done ($1.97).
The reviewer test is also done ($0.50): we deleted the rule, and 5 of 5 reviews noticed it as point 1.
Owner costs (service charge, repairs) are now in `sim.py`; both engines still agree.
The dollars regret (Russia, 2013) had one real run ($1.98): 5 of 6 expected rules were in the model, 1 only in the text.
Three regrets far from homes and banks (smoking, moving abroad, cafe) had real runs ($6.02): 16 of 18 expected rules were
in the models. So the LLM can write rules for new topics.
Does it give the same answer twice? The cafe regret ran 4 times: the job is always richer in the middle (by £60-81k), but the
chance that the cafe wins goes from 1% to 23%. So trust the direction, not the exact chance.
Also useful, free: show who is ahead in each year, because this answer depends strongly on the last month.

The bar for 5e: 9 of 10 runs find the rule = good enough for mortgages. 4 of 10 = we learned the limit.

## Plan

- [x] 1. Simulator with fixed blocks: homes and admissions (`sim.py`)
- [x] 2. Agent loop written by hand (`agent.py`), and the same agent on the Claude Agent SDK (`local.py`)
- [x] 3. Evidence: every researched number is a saved fact with a range, date and source
- [x] 4. Second country: Britain (`rules.py`)
- [ ] 5. Generic version, next to the current one
  - [x] 5a. Move hidden guesses out of the code, so the user sees them: job loss, exam luck, grades weight,
        refinancing markup, limits of the bank
  - [x] 5b. Move country knowledge out of the `SYSTEM` prompt into files that are loaded only when needed
  - [x] 5c. The LLM writes a model description (state, monthly steps, events, facts). One generic engine runs it
  - [x] 5d. Code checks each description: sources, units, no money from nowhere, two equal lives give zero.
        A second LLM looks for missing rules
  - [ ] 5e. (1 of 10 real runs done, rule found) The main test: remove the British rules from the prompt. Does the agent find by itself that the mortgage
        rate changes after 2-5 years? Run it 10 times. The current version gives the answers to compare with
- [ ] 6. (8 cafe answers compared, `--times` is built, no real run of it yet) Tests for the agent itself: the same regret 5 times, how different are the answers?

## Proposed, not decided (2026-12-25)

- Phoenix (local, `uvx arize-phoenix serve`) to look at the steps of a run. License: Elastic 2.0.
- Inspect AI or Pydantic Evals for stage 6 (same regret many times, scores).
- Pydantic AI, if we ever need other LLMs than Claude.
- Not now: LangChain, LangGraph, CrewAI (one agent, one reviewer, no long pauses), Langfuse (good, but heavy locally).

Goal 3 means: people take the code from GitHub and run it with their own Claude, as today. Not a topic now, so no MCP
server and no other ways to share it.

## Boss and workers (`team.py`, `--team`), built 2026-12-25, three real runs

The idea: the LLM decides the next step, creates workers, collects their work, and needs fewer over time.
1. The boss (Opus) writes the model with guesses. The engine measures how much each guess moves the answer.
2. Only guesses that move it by 5% or more can get a worker (Haiku), at most 5 at once and 10 in a run, $0.15 each.
3. A worker returns number, range, url and quote, and says "exact", "close" (and what is different) or "no". Code downloads
   the page (`pages.py`) and looks for the number. The boss gets the real text around it.
4. The boss judges the reports, saves the good numbers and calls `run_again`. Nobody asks about the same input twice,
   so the list gets shorter and the work must end.

First real run: 1 round, 3 of 10 workers, $0.14 for all three. 1 of 6 numbers found, 0 used. Repaired after it:
- A worker that saw £100,000-150,000 a year (Sage) said "not found", because the page has no year. Now it can say "close".
- The "exact quote" was a sentence of the LLM that reads pages for us. Now code looks at the real page. Only an exact match
  that is on the page can become a "source", and only for its own fact. Everything else can still be used as a guess.
- The boss wrote official numbers from memory. Now it searches for them, and code refuses a guess with low = high
  (except 0, 1 and 2), because an exact number needs a page.
- All 3 workers wrote fact names wrong at first. Now code repairs "rent: yearly rent of ..." to "rent".
Second real run: 0 workers. The last result listed 13 guesses to ask about and 10 free workers, and the boss wrote the verdict
8 seconds later without a reason. The prompt asked for workers, but no code required them. Repaired: a stop hook (`before_end` in `local.py`) asks
`TeamToolbox.unfinished()`. The boss cannot finish until each of the top 5 guesses has a worker or a reason (`skip_workers`),
and until new numbers were used in a run. After 3 reminders we let it finish, and the report shows a warning.
Third real run: the workers worked. 2 rounds (3 workers, then 2), $0.26 for all five, and no reminder from the stop hook was needed.
- 0 exact numbers, 7 "close" answers. One of the 7 is not a finding: it is the base "February 2020 = 1".
- The boss read the differences well: it kept every worker number as a guess with a wide range.
- 6 facts changed, but only one clearly: cafe sales in May 2021, 0.75 -> 0.9 of the level before covid (ONS). The range of the
  most important guess, sales, is almost as wide as before (6,000-18,000 -> 6,000-17,000 a month).
- The cafe wins in 12.5% before the workers and 9.8% after. This is smaller than the difference between two runs (1-23%).
- New problem: the boss changed no rule after the review. In the 6 earlier cafe runs it always did. After the review it had a
  list of guesses to ask about, and then `run_again`, which repeats the same rules. We have one such run, so the cause is a guess.
Conclusion: the good numbers for a small cafe are probably not on open web pages. More workers do not repair that.
What did help: the boss searched for official numbers, and code refused exact numbers from memory (2 times).
The page check cannot read PDFs, pages made by JavaScript, or sites that refuse robots (Sage, sometimes). We do not work around a
refusal. It read 42 of the 44 source pages of the cafe runs; the other 2 are PDFs.
Now the generic version uses this check for every source, see "Two checks". The normal version still trusts the page reader.
We ran the check by hand on the boss's 26 sources of the second run: 16 on the page, 4 pages not readable, 6 not on the page.
The 6 (VAT 20% and 12.5%, Bounce Back Loan 25% and £50,000) look right, but the saved url does not show them.
Limits: even a real quote does not prove that the number is for the right year or thing. The boss must judge that.

## Two checks in the generic version (built 2026-12-25, two real runs)

Both are in `ModelToolbox` (`generic.py`), so `--generic` and `--team` have them. The normal version for homes does not.
1. **Sources.** `save_fact` has a new field `number_on_page`: the number as the page writes it ("806" pence, "20% and 9%").
   Code opens the page. Number found: saved, and the agent gets the text around it. Not found: refused. Page not readable:
   saved, and the report says "page could not be read".
2. **Review.** The agent must answer each numbered point with `answer_review`: "changed" or "not_changed" with a reason.
   For "changed" it names the parts, and code compares them with the reviewed model. The stop hook asks for missing answers,
   at most 3 times. The user sees all answers in the report.

Tried on saved runs, without an LLM: the points were counted correctly in all 15 saved reviews. Of 150 old sources, 95 were on
the page, 14 pages were not readable, 41 were not found. But many of the 41 are sums or other units (all 12 cigarette prices),
and they pass when the number is written as on the page. Really not there: VAT 20% and 12.5%, ONS 90.0% on the Welsh ONS page.
Limits: a small number without a % ("3 months") can be found in a wrong place, so the agent must read the text around it.
Code sees that a part changed, not that the change is a good answer to the point.
First real run (cafe, one agent, about $2.80): it reached the limit of $2.50 for the main agent, so there is no verdict.
- Sources: 24 accepted, 20 seen on the page, 4 on one page that code cannot read (FRED). 1 was refused by the page check (Bounce
  Back Loan, 25%). For the other number of that loan the agent then gave a page that really shows it.
- Review: 6 of 6 points answered without a reminder, all "not_changed". For 4 of them the honest reason was "no budget".
- Why no money: up to the first model everything cost as usual (about $2.20 for tokens, and web searches). In older runs the main
  agent cost about $1.90-2.30, so the limit was always close. The checks are cheap: all 82 facts were sent in one request.
- 8 exact numbers were saved as guesses from memory (VAT 20%, tax limits). Now the one-agent version refuses this too.
- One guide for coffee shops gave the shares of food, staff and rent. It is recent, but the model uses it for 2019 (review point 6).

Second real run (limit $3.50 for the main agent, $3.55 with the reviewer, 11 minutes): complete.
- Review: 4 of 6 points changed the model (lasting bad luck, VAT limit, fixed part of staff cost, business rates with the bigger
  grant), and code confirmed the parts. 2 points were not changed, with real reasons. No reminder was needed.
- The review moved the cafe's chance to win from 11% to 7%. Cafes that live 5 years went from 38% to 26%, further from the ONS
  number (38%). The agent told the user about this.
- Sources: 27 in the last model, more than in any older cafe run (12-26). Code refused 3 numbers that were not on their page, and
  5 exact guesses.
- After a refused exact guess the agent found a page 2 times of 5 (loan term, tax limit), and wrote the model without the number
  once. But 2 times it only put a tiny range around its number (VAT limit 84,000-86,000). It also did this with the Restart
  Grant (7,500-8,100) after the page check refused it. The user sees "guess", but such a range is not honest.
- Our bug: a fact named "rates_line" (15,000 pounds) was refused as a percent, so the next model failed. Fixed.

## Several runs of one regret (`many.py`, `--generic --times 3`), built 2026-12-25, no real run yet

- The first run goes alone: it asks the user and decides the frame of the question (labels, currency, first and last month).
  The others start together, get the user's answers, and `run_model` refuses another frame.
- The others do not see numbers or rules of the first run. If they did, they would copy them, and agreement would mean nothing.
- Code writes the comparison: who wins in the middle, the range of the gap and of the chance. No average: the models are not a fair
  sample of anything. It also prints one full answer, from the run in the middle.
- `uv run python -m regret.many a.json b.json` compares saved runs for free. On 8 cafe answers: the job wins in all 8, by
  60,100-117,000 pounds; the cafe wins in 1% to 23% of the lives. This is the test of the summary on real data.
- The agent now must run its main version last, because the comparison uses the last model of each run.

## Known problems

- The chance to win is not stable between runs (cafe: 1% to 23% in 8 runs). A single run does not say this. `--times` does.
- In cafe-2 and cafe-3 fewer cafes live 5 years (20%) than in reality (about 38%). The agents saw it and told the user, but
  did not fix it. The version after the review was further from the real number than the first one.

- Limits of the generic language: exactly two lives; steps of one month (no daily trading); a price cannot move randomly,
  it follows the facts and the range only shifts the whole line; people do not react to prices unless a step says so.
- `GENERIC_SYSTEM` refuses regrets that are not about money, but the engine can run them (exams).
- The answer uses one last month. In the dollars regret, 70 or 103 roubles for a dollar changes the winner.
  The report does not show this.
- Far from official data most numbers are guesses: cafe 56 of 72, moving abroad 45 of 53, smoking 9 of 32.
- (now a rule in code, two real runs: 0 of 6 and 4 of 6 points changed) The agent may ignore the review. In the dollars run the reviewer said "fix points 1 and 2 first", and it fixed neither.
  In the third `--team` run it changed no rule, and the user was told about only 2 of the 5 points (pension, tax on early losses).
- Generic: each new model overwrites the picture, so it shows only the last one (in the dollars run: cash at home).
- WebFetch is also an LLM that reads the page, and it can copy the wrong row (see the log, dollar rate for 2023).
- Owner costs of the Manchester example are weak: the Hamptons number (£2,136 a year, North West, 2024) was seen only in
  a search result, because the page blocks robots. 2019 is calculated from it, and repairs (£700 a year) are a guess.
- `examples.petersburg` has no owner costs. The new tool fields were not tried in a real run yet.
- Our guesses in `sim.py` and `rules.py` are now printed in the report, but they still have no source.
- The generic engine checks wrong rules, not missing ones. Only the reviewer looks for missing rules.
- The generic version works only through the local Claude, not with `--api`.
- The reviewer reads only the first model that works, not the corrected one.
- Generic models have no inflation, and cash below zero is a free loan (the report shows how often it happens).
- `find_the_rule.py` finds loan rates by words in names and notes. Read the models of the first real runs by eye.
- The normal version has only two kinds of simulation. Other regrets (bitcoin, dollars) are refused honestly.
- Normal version (homes, admissions): "source" means only that the url was in the search results.
- `agent.py` (`--api`) has never talked to the real API, only to prepared answers.
- Never tried with real data: old Russian exams (before EGE) and British universities.
- The agent missed a real number once (Petersburg price for the end of 2020) and used a guess.

## Decisions

| Decision | Why |
|---|---|
| Numpy, not numba | the biggest real model needs 0.6 s for 10,000 people and 7 s for `what_matters`; a whole run takes 4-8 minutes, mostly waiting for the LLM. Our formulas come as data, and numba is made for fixed code |
| The engine decides which guesses are worth a worker | an LLM would ask about everything; the math knows what moves the answer |
| A step that must happen is checked by code (stop hook) | the boss ignored the same step in the prompt |
| History is fixed, only personal things are random | we know what prices did after 2018 |
| Both lives share the same luck | otherwise noise hides the difference |
| The LLM proposes, the code checks | a prompt is a request, not a guarantee |
| Code prints the final numbers | the LLM cannot change them on the way |
| Start with fixed blocks, generic later | a strange answer is easier to explain; gives a baseline |
| Local Claude is the default, `--api` is optional | no API key is needed |
| The LLM writes data, not Python code | a small language can be checked: units, sources, money that only moves |
| Only 0, 1 and 2 in formulas | every other number must be a fact that the user can see |
| The reviewer sees only the description | it cannot be convinced by the reasons of the first LLM |
| 5e tests how the model behaves, not its words | an answer can mention a rule that the model does not use |
| Any website is allowed, not only official data | official data is not enough, and Rosstat blocks robots |

## Real runs

Logs are in `runs/`. This folder is not meant for git, so copy a log elsewhere if it must survive.
Prices are what the usage would cost at API prices.

| Regret | Log | Result | Cost |
|---|---|---|---|
| Petersburg flat, 2018 or 2020 | `live.jsonl` | half repaid: 89% or 55% | $0.99 |
| Reviewer, rate rule deleted, 5 times | `find-the-rule/review-*.txt` | noticed 5 of 5 | $0.50 |
| Bitcoin in 2012 | `20261224-165939.jsonl` | refused honestly | $0.02 |
| MSU (ВМК) or Polytech, 2015 | `live-university.jsonl` | 8%, but Polytech 95% was silly | $0.44 |
| The same after the fix | `live-university-2.jsonl` | 0% with the real exams, 8% if all were taken | $0.46 |
| Manchester flat, 2018 or 2021 | `live-manchester.jsonl` | half repaid: 12% or 0% | $0.70 |
| Stop smoking in 2014, England | `three-regrets/20261225-124513/smoking` | £43k if every pound is saved, £14k if half of a fixed amount | $1.34 |
| Krakow to Berlin in 2016 | same folder, `abroad` | Berlin richer in 84%, by 132,000 zloty in the middle | $2.28 |
| Cafe in Manchester, January 2019 | same folder, `cafe` | job £134k, cafe £53k; the cafe wins in 16% | $2.40 |
| The same cafe, 3 more times | `three-regrets/20261225-125922/cafe-1` to `-3` | the cafe wins in 23%, 3%, 1%; details in the log | $7.44 |
| The same cafe with workers (`--team`) | `three-regrets/20261225-131605/cafe-1` | job £133k, cafe £39k; the cafe wins in 5% | $2.65 |
| The same cafe, `--team` after the repairs | `three-regrets/20261225-143627/cafe-1` | job £133k, cafe £63k; the cafe wins in 8%. No workers were sent | $2.76 |
| The same cafe, `--team` with the stop hook | `three-regrets/20261225-163343/cafe-1` | job £119k, cafe £3k; the cafe wins in 10%. 5 workers | $2.67 |
| The same cafe, one agent, two new checks | `three-regrets/20261225-202842/cafe-1` | no verdict (limit reached). First model: job £136k, cafe £55k; the cafe wins in 10% | about $2.80 |
| The same cafe, one agent, limit $3.50 | `three-regrets/20261225-210446/cafe-1` | job £142k, cafe £27k; the cafe wins in 7% | $3.55 |
| Dollars or roubles, Russia 2013, generic | `20261225-121152.jsonl`, `dollars-2013/` | dollar deposit 3.27 million, rouble deposit 3.21, cash dollars 2.62: almost equal | $1.98 |
| The same Manchester regret, generic, no hints | `find-the-rule/20261225-095902-1.json` | 2018 buyer richer by £36k (5-year deals) or £50k (2-year); half repaid 0% | $1.97 |

## Papers we use

- [AuditForecast](https://aclanthology.org/2026.findings-emnlp.1608/): choose the model first, then search only for its numbers
- [AgentBayes](https://alexfarhang.github.io/agentbayes): keep data in a sandbox, pass short reports between agents
- [Automated Statistical Model Discovery](https://arxiv.org/abs/2402.17879) and
  [ModelSMC](https://arxiv.org/abs/2602.18266): propose, run, criticize. Their scoring needs real outcomes, and we have none
- [OpenEstimate](https://arxiv.org/abs/2510.15096): LLMs are often too sure (read only as a search summary)
- [G-Sim](https://arxiv.org/html/2506.09272v1): an LLM writes simulator code (read only as a search summary)
- [Sentence-to-Model](https://doi.org/10.1145/3722212.3725134): only the abstract was readable

## Log

### 2026-12-27
- The public repository has one demo (`examples/petersburg.py`), no logs or run files. The other demos and their tests
  (`tests/test_demos.py`) are local only. The history was rewritten to one commit after the license.
- A fresh clone passes its tests and `examples.petersburg`. A real agent run from a clone is not tried yet.

### 2026-12-25
- Built `--times`: ask the same regret several times and show the range. Pictures are now drawn one at a time (pyplot has a global
  state, and several runs can draw together).
- The one-agent version ran from start to end with all checks: 6 of 6 expected rules, $3.55. The limit for the main agent is now
  $3.50 (`DOLLARS` in `generic.py`), also for `--generic`, `--team` and `find_the_rule`.
- Real run with the two checks: they work, but the money ended before the verdict. The json of this run says $0.31, which is only the
  reviewer. Fixed: the cost is now saved also when a run stops at its limit.
- Privacy: no user name or absolute path in files. Logs hide the home folder now, and 14 old logs were cleaned (only the paths).
- The page check and a review rule are now in the one-agent generic version. A test on real pages found two mistakes in the page
  check: "6%" was found in "6 April", and an almost empty page (filled by a script) counted as "number not there". Both fixed.
- Third real `--team` run, cafe: 5 workers in 2 rounds, $2.67, about 10 minutes. 46 guesses and 15 sources. The job wins again.
  38% of the cafes live 5 years, close to the ONS number for all firms (38.4%), although the reviewer expected too many.
  Sources by hand: 11 of 15 on the page, 1 page not readable, 3 not on the page (sums such as 20% + 9% = 29%).
- The worker step is now a rule in code, with reasons that the user sees. Replayed on the saved model of the second team run:
  the rule would have stopped the boss. No full real run yet.
- Tiny real test of the stop hook with Haiku: the task did not mention a tool, only the hook asked for it, and the agent called it.
  It proves that the hook works with `query()`. It does not prove that the big boss will use workers well.
- Second real `--team` run, cafe: 45 guesses and 26 sources (first team run: 74 and 9; one agent: 38-54 and 12-14). This is not
  thanks to workers, because the boss sent none. Many new sources are easy official numbers (minimum wage, tax, VAT), and
  the important numbers (sales, pay after coming back, staff) are still guesses.
- Repaired the workers after their first run: "close" answers, a check on the real page (`pages.py`), no exact numbers from
  memory. Tested offline and on real pages, without an LLM. The first version of the check showed the wrong place on a page
  (£42.6k is the average pay in Bury and also the median in Manchester), so now the closest words decide.
- First real run with a boss and workers, the cafe regret. 6 of 6 expected rules, $2.65, 9 minutes. Same direction as the 4
  runs of one agent, the cafe wins in 5%. But 74 of 85 numbers are guesses and 9 have a source (one agent: 38-54 guesses,
  12-14 sources). The boss used one round only, so we did not see the rounds get smaller. The workers were honest: they
  invented nothing. The boss was honest too: it told the user that the workers found no good source for sales.
- The same cafe regret 3 more times, one agent each ($2.59, $2.59, $2.26). All numbers in thousand pounds, last version:

  | Run | Cafe: low / middle / high | Job, middle | Cafe wins | Open after 5 years | Moves the answer most |
  |---|---|---|---|---|---|
  | first | 6 / 53 / 261 | 134 | 16% | 35% | sales |
  | cafe-1 | 9 / 63 / 312 | 130 | 23% | not measured | sales |
  | cafe-2 | 13 / 51 / 110 | 131 | 3% | 20% | pay after going back to the office |
  | cafe-3 | 1 / 50 / 81 | 111 | 1% | 20% | pay after going back to the office |

  Stable: who wins, the middle of the cafe, covid with its grants. Not stable: the good end, so also the chance to win.
  Different rules: cafe-2 has no Bounce Back Loan, cafe-3 forgot the employer's part of the pension (so its job is poorer).
- Built the boss and workers (`team.py`), 13 offline tests, no real run yet.
- Three real generic runs at the same time, invented people, expected rules written before (`experiments/three_regrets.py`).
  Cafe 6 of 6: it found covid by itself (lower sales by month, three grants, Bounce Back Loan), and the job after closing.
  Abroad 5 of 6: nobody comes back home, and the answer does not say so. Smoking 5 of 6: starting again is only in the text.
- The review helped this time. Cafe: early closures went down, the cafe's chance to win went from 10% to 16%. Abroad: the two
  salaries are now linked (same person). Not fixed, but told to the user: B2B contracts, buying a flat.
- The cafe agent compared its model with a real number (38.1% of such businesses live 5 years), saw that too many cafes
  closed, and raised its sales guess. The final model gives 35%. Good idea, but it means that sales are fitted, not found.
- Numbers: every "source" value appears in the text that the agent saw (a loose check for small numbers). Exact in the
  original: 12 cigarette prices (ONS), 4 minimum wages (GOV.UK), 2 euro rates (ECB).
- Models: Opus 5.6 $4.71, reviewers $0.52, and Haiku 5.5 $0.79. Claude Code already uses Haiku, probably to read web pages.
- How generic is the engine? `examples/many_regrets.py`: bitcoin with a lost password, smoking, moving abroad, university
  with a loan, a cafe, car or taxi, exams without money. All 7 can be described. This does not show that the LLM can do it.
- That test found an engine bug: 3 was stored as 3.0000000000000004, so "tried < 3" allowed a fourth try. Fixed.
- Frameworks compared, see "Proposed".
- Real generic run: "I should have kept my savings in dollars in 2013", example person with 1,000,000 roubles.
  First real use of the `--generic` command. Expected rules were written before the run (`runs/dollars-2013/expected.md`).
  In the model: changing deposit rates, bank margin, deposit or cash dollars, tax with its yearly limits, one currency.
  Only in the text: limits and fees for dollar accounts after March 2022.
- My own guess before the run was half wrong: I forgot that dollar deposits paid 2-4% in the first years.
- Calculated again by hand with middle values: 3.29 and 3.20 million, the same as the model.
- All 15 dollar rates compared with cbr.ru: 13 right. January 2018 is one day off. "January 2023" = 75.19 is really
  15 March 2023; the right number is about 68. The page reader took the wrong row. No effect on the answer here,
  because only the first and last rates matter.
- Reviewer: point 5 (the selling fee may be lost) was a false alarm. Point 1 is important: moving the money to a 20%
  deposit for 3 months in March 2022 gives about 3% more, enough to remove the lead of dollars.
- Owner costs: `fees` and `repairs` in `HomeLife`, two new tool fields, both guides, the Manchester example on both
  engines. The `Toolbox` refuses empty repairs and yearly numbers. If there are no fees, the report says so.
  Manchester before and after: wealth £185k/£128k -> £161k/£112k, gap £57k -> £49k, half repaid 12% -> 3%.
  The generic engine gives £159k/£110k, gap £49.5k, 3%. Petersburg did not move (0.802 / 0.464).
  The real generic run said £50k for 2-year deals. Good sign, but not a proof: both use the Hamptons index.
- 5a: hidden guesses are in one place (`HOME_GUESSES`, `ADMISSION_GUESSES`) and printed in the report.
- 5b: country knowledge moved from the prompt to `regret/guides/`. Not tried yet with a real run.
- 5c: `engine.py`. The Manchester regret written as data gives almost the same answer as `sim.py`: wealth 182k/126k
  against 185k/128k, half repaid 10% against 12%.
- That comparison found a bug in the new engine: wide ranges of shares went far above the limit (0.5 became 3.2),
  and "half repaid" was 35%.
- 5d: checks in the engine, and a reviewer (second LLM).
- 5e, reviewer test: a Manchester model with the rate rule deleted, 5 reviews, $0.50. All 5 put the missing rule first
  and explained it correctly (5-year deals hurt the 2018 buyer more, 2-year deals hurt the 2021 buyer more).
  All 5 also found missing owner costs. The test was a little easy: the unused later rates stayed in the model, and one
  review mentioned them. Without a repeated test on less famous rules we cannot say that the reviewer finds everything.
- The reviewer can be wrong: 4 of 5 said that the price of June 2021 may be a peak. Land Registry says no:
  176,007 in March, 176,126 in May, 176,242 in June, 170,667 in September, 179,676 in December.
  June 2020 (137,731) really is a dip, but nobody buys in that month.
- Reviews now run 3 at a time. Land Registry answers "429" to many requests at once, so ask one by one.
- 5e, first real run: rule found, new rate every 5 years, and a second version with 2 years. The main prices, rates and
  salaries are in the pages. Old version: gap £57k. Generic, 2 years: £50k. The difference is the service charge of
  flats, which our old version does not have; without it the generic model gives £58k.
- Weak points of that run: no job loss or other luck, so "0% of 10,000 runs" sounds too sure (now a warning).
  The report showed only the last version, but the verdict used another one (fixed, now all versions are shown).
  The reviewer did not know how ranges are drawn (fixed in `HOW_TO`).
- 5e: the script and its tests are ready. The answers of the old Manchester run said "2-year fixed rate",
  so the old run was not a fair test of this rule. The new answers do not say it.

### 2026-12-24
- Read the papers, chose the design, built the simulator, tools, agent loop and tests.
- Added the local Claude version. Fixed: an error when the SDK closes; pages with "403" were counted as opened.
- Added admissions fixes: what really happened is 100%; required exams are checked first.
- Added Britain: new mortgage rate after the fixed years, bank limit by income, offer rates.
  With the old mortgage rule, the 2021 buyer in Manchester looked £15,000 too rich.
- Talked about making it generic. The result is stage 5 of the plan.
