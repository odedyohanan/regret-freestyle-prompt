# Regret check

You write: «Эх, надо было брать квартиру в Питере в 2018-м, а не в 2020-м!»
The agent finds real numbers, simulates thousands of lives and answers with chances.

## Run

```bash
uv run python -m examples.petersburg     # no LLM, no key, free
uv run pytest                            # tests, also free
uv run python -m regret "Эх, надо было брать квартиру в Питере в 2018-м!"
```

For other regrets (smoking, a cafe, moving abroad) add `--generic`: the agent writes the rules itself. It costs about $2.50-3.50.
Add `--times 3` to ask 3 times and see how stable the answer is. This costs 3 times more.

The last command uses the Claude Code on your computer and its sign-in. You need no API key.
The usage counts against your Claude plan. If `ANTHROPIC_API_KEY` is set, Claude Code may use that key instead.

There is a second way, directly through the Claude API. It is paid separately:

```bash
uv run python -m regret --api "Эх, надо было брать квартиру в Питере в 2018-м!"
```

It needs access: `ant auth login   # or set ANTHROPIC_API_KEY`,
ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart.

Both ways stop after about $3 of usage ($3.50 with `--generic`) or a fixed number of turns. The limit is checked between answers,
so the last answer can go a little over it.

## Lesson 1: what is an agent?

An LLM only writes text. It cannot open a page or calculate 10,000 lives. So our program makes a deal with it:

```
messages = [the regret]
repeat:
    reply = ask the LLM (messages + list of tools)
    if the reply asks for no tool:  this is the final answer, stop
    run the tool it asked for
    add the reply and the tool result to messages
```

This is the full idea. The real version is `run_agent` in `regret/agent.py`. Compare it with these six lines.

Three things to notice:

1. **The LLM has no memory.** We send the full conversation every time. `messages` is the memory.
2. **The LLM decides the next step, but our code does it.** So our code can check everything and say no.
3. **An error is also an answer.** If the LLM makes a bad call, we send the error text back, and it usually fixes it.

### The same agent without our loop

`regret/local.py` does the same job, but the Claude Agent SDK runs the loop. Read both files side by side:

| | `agent.py` (`--api`) | `local.py` (default) |
|---|---|---|
| Who runs the loop | our code | Claude Code |
| Web search | on Anthropic's servers | tools of Claude Code |
| Our tools | sent as a list | given as a small MCP server inside our program |
| Limits | we count turns and dollars | we only set the numbers |
| Good for | understanding every step | less code, no API key |

MCP is a common standard for giving tools to an LLM. `tools.py` and `sim.py` are the same in both ways.
Claude Code can also run commands and edit files. We switch that off: this agent can only search,
open pages and use our own tools.

## Lesson 2: who does what?

| Job | Who | Why |
|---|---|---|
| Understand the regret, search, choose numbers, joke | LLM | needs language and judgment |
| Check urls, units and ranges | `tools.py` | must work the same way every time |
| Calculate the lives | `sim.py` | can be tested |
| Print the final numbers | `__main__.py` | the LLM cannot change them on the way |

Every number is a *fact* with a value, a range, a date and a type: `source`, `user` or `guess`.
The simulation accepts prices, rents, salaries, rates and scores only as saved facts.
The check proves that the page was in the search results. It does not prove that the number is really on it.

## Lesson 3: the math

- **The past is not random.** Prices follow the real history. Only personal things are random.
- **Both lives share the same luck.** So the difference comes from the choice, not from noise.
- **Known score and known cutoff means yes or no.** Chance appears only where we do not know something.
- **10 people per place does not mean a 10% chance.** If everyone applies to 5 programs, it is closer to 2 people
  per place. After that, your strength among these people decides.

## Lesson 4: right numbers, wrong model

The agent can find perfect numbers and still be wrong, if the model does not fit the country.
In Russia a mortgage rate is usually fixed for the whole loan. In Britain it is fixed for 2-5 years, and then a new
rate comes. So the rules live in one small file, `regret/rules.py`:

| | Russia (RU) | Britain (GB) |
|---|---|---|
| Mortgage rate | fixed for the whole loan | new rate after every 2-5 years |
| The bank says no if | the payment is above half of income | the loan is above 4.5 yearly incomes |
| First payment | from 15% | from 10% |
| Costs of an owner | repair fund, repairs, tax | service charge (flats), repairs |
| Extra payments | no limit | up to 10% of the loan a year |
| University | exam points against the passing score | share of applicants who got an offer, grades, minimum grade |

The agent refuses other countries. To add one, write its `Rules` and a short text in `regret/guides/`.
The agent opens a guide only when it needs it, so the main prompt stays short.

## Lesson 5: the LLM writes the rules

Lessons 1-4 have a limit: we must write the rules of every country and every kind of regret by hand.
The generic version (`--generic`) turns this around:

| | Normal version | Generic version |
|---|---|---|
| Who writes the rules | we do, in `sim.py` and `rules.py` | the LLM, as data (a *description*) |
| What it can check | homes in RU and GB, universities | any regret about money |
| If a rule is missing | we see it in our code | nobody may notice. This is the main risk |

Why data and not Python code from the LLM? Because the language is small, the engine (`engine.py`) can check it:

- **Money only moves.** From an account to an account, or from and to "world". So it cannot appear from nowhere.
- **Every number is a fact.** Formulas may contain only 0, 1 and 2. `loan * 0.05` is refused.
- **Units.** `loan * rate + loan` is refused: a yearly rate needs a time, `loan * rate * month`.
- **Equal lives give zero.** There is one description for both lives, and only the inputs differ.

The page reader is an LLM too. In the dollars run it gave the rate of 15 March 2023 as the rate of January 2023, and our
code accepted it: the url was real and the number was on the page. Only a comparison with cbr.ru showed the mistake.

These checks find *wrong* rules. They cannot find *missing* rules. For that, a second LLM reads the description.
It does not see the conversation, so the reasons of the first LLM cannot convince it.
We tested it: we deleted the British rate rule from a good model, and it noticed 5 times out of 5. But 4 times it also
said that one price looked wrong, and that price was fine. So a review is a list of things to check, not a list of facts.

We ran one British mortgage regret on both engines. In our first try the generic engine
said "half repaid: 35%" and the old one 12%. The new engine had a bug: a share from 0 to 0.5 could become 3.2.
Without the old version, 35% would look fine. **Keep a simple version that you trust, and compare.**

It also works the other way. The generic agent included the service charge of British flats, and our old version did
not. All 5 reviews named the same hole. After we added these costs, the 2018 buyer is richer by £49,000, not £57,000,
and the chance to repay half of the loan fell from 12% to 3%. The trusted version can be wrong too.

How do we know if the LLM found a rule? We do not search for words in its answer. We raise mortgage rates by 3 points
one year after the purchase, and look if the loan in its model feels it. Testing what a model *does* is safer than
reading what it *says*.

Can it leave homes and banks? We ran three regrets from other parts of life: smoking, moving abroad and opening a cafe.
Before the runs we wrote down 6 rules for each, and 16 of 18 were in the models. For the cafe of 2019 nobody mentioned covid,
but the agent added the closed months and the state help. The weak side: for the cafe, 56 of 72 numbers are guesses.
**Good rules with guessed numbers show what matters. They do not give an exact answer.**

## Lesson 6: a boss and workers

One agent does everything in one long conversation. With `--team` there is a boss (a big model) and workers (a small,
cheap model). Each worker is a new agent with its own empty conversation, one question and a small budget:

```
the boss writes a model, many numbers are guesses
repeat:
    the engine measures which guesses move the answer by 5% or more
    the boss sends workers, one for each of these guesses
    each worker searches and returns: number, range, page, quote, and "exact", "close" or "no"
    the code looks for the number on the real page, the boss decides if it fits
    the boss runs the model again with better numbers
until no important guess is left, or the limit is reached
```

- **The LLM decides the next step, the math says what is worth the money.** In our cafe model there were 32 guesses, and only
  10 could get a worker.
- **It must end.** Nobody asks about the same number twice, and there are at most 10 workers in a run. So the list gets shorter.
- **Workers send short reports, not pages.** The boss does not have to read everything that they read.
- **More agents are not always better.** In our first real run, 3 workers found 1 of 6 numbers, and the boss did not use it.
  One worker saw a useful number (yearly sales of a normal cafe), but the page did not say the year, so it answered "not
  found". One agent alone used the same number. This is how details are lost between agents. A strict question gives an
  honest "no", but the boss needs to hear "almost". So now a
  worker can also answer "close", and say what is different.
- **Check what your check really checks.** Our code accepted an "exact quote" that was not on the page. It was a sentence of
  the LLM that reads pages for us. Now plain code (`regret/pages.py`) downloads the page and looks for the number.

- **A prompt is a request, not a rule.** In our second real run the boss had 10 free workers and a list of 13 important
  guesses. It sent nobody and wrote the answer. If a step must happen, code has to require it. Now a *stop hook* does this: Claude
  Code calls our function when the agent wants to finish, and the function can answer "no, first do this". The boss may also
  skip a guess, but it must give a reason, and you see the reason.
- **Measure if the new part helps.** In our third real run everything worked: 3 workers, then 2, then the end. But they found
  no exact number, and the chance that the cafe wins moved only from 12.5% to 9.8%. Two runs of one agent differ more than that.
  Good workers cannot find a number that nobody published.
- **A new step can push out an old one.** In the same run the boss had a review and a list for workers. It did the list, and
  changed no rule after the review. In all 6 earlier cafe runs it had changed the rules.

See `regret/team.py`.

We did not improve the workers more. But two of their checks were useful, so now the normal generic agent (`--generic`) has them:

- **A source must show its number.** The agent copies the number as the page writes it, and code looks for it there. Then the
  agent sees the real text around it. If the number is not there, it is not a source.
- **Every point of the review needs an answer.** If the agent says "changed", code compares the new model with the old one. If
  it says "not changed", you see the reason.

In the first real run with these checks the agent answered every point and changed nothing, because its money was finished. With a
higher limit it repaired 4 of 6 points. **A new required step needs its own budget.**

Our check had mistakes too. On a real page it found the tax "6%" in the date "6 April". **Try a check on real data before you
trust it.**

## Lesson 7: ask the same question again

An LLM does not write the same model twice. We asked about the cafe 4 times. The job was richer in the middle every time,
by £60,000-81,000. But the chance that the cafe wins was 16%, 23%, 3% and 1%.

10,000 simulated lives do not help here. They show the luck *inside* one model. The difference *between* the models is
hidden until you run the agent again. **Trust what repeats: here it is the direction, not the exact chance.**

Now `--generic --times 3` does this for you. Experts call it an *ensemble*. Two choices matter here (`regret/many.py`):

- **All runs must answer the same question.** The first run decides the names of the lives, the currency and the months, and code
  requires the same from the others. Otherwise we compare different things.
- **But they must not see each other's model.** An LLM likes to copy a ready answer. Then "3 of 3 agree" would mean nothing.

And one limit: the same LLM writes all the models. If it does not know a rule, it can miss it 3 times.

## Try it yourself

1. In `examples/petersburg.py`, change `extra_share` to 0 and run it. Why does the result change so much?
2. In `simulate_homes`, use `Luck(n, months, seed + 1)` for the second life. Look at `first_minus_second_5_50_95`.
3. Run the agent and open the `.jsonl` file in `runs/`. Find the moment when it chose its first search.
4. Add a tool `usd_rub(month)` that reads the exchange rate from cbr.ru. You need a description in `TOOLS`,
   a method in `Toolbox`, and its name in `Toolbox.names`. Now you can check "I should have bought dollars in 2013".

## What the model does not know

- No inflation in the answer. Both lives end in the same month, so the comparison is still fair.
- No maternity capital or family mortgage. In Russia refinancing happens at most once.
- Repairs are usually a guess. `examples/petersburg.py` has no owner costs at all, so owners look a little too rich there.
- British limits are simple versions: some banks give more than 4.5 incomes or ask for a 5% first payment.
- In Britain grades are 40% of the university decision. This is a guess. Scotland has other exams and fees.
- Job loss (5% a year), exam-day luck (20%) and the bank rule (payment up to half of income) are guesses.
  The report now prints them under "Our own guesses".
- City averages describe the people who live there, not what would happen to you.
