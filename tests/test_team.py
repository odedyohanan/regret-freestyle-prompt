"""Boss and workers without any real LLM. A worker gets prepared web pages, the boss gets prepared workers."""
import asyncio
import copy
from dataclasses import replace

import pytest
from claude_agent_sdk import AssistantMessage, ToolResultBlock, ToolUseBlock, UserMessage

from regret import team
from regret.engine import EXAMPLE
from regret.generic import REMINDERS
from regret.local import options, run_local
from regret.pages import NOT_ON_PAGE, ON_PAGE, UNREADABLE
from regret.team import WORKER_MODEL, WORKER_SYSTEM, REPORT, TeamToolbox, WorkerBox, team_system, team_tools
from tests.test_agent import fact
from tests.test_engine import gold_facts
from tests.test_local import done

PAGE = "https://example.org/rents"
TEXT = "**Rents 2019**\nThe average rent of a small shop was £15,000 a year in 2019."


def answer(**change):
    return {**dict(fact="rent", match="exact", difference="", value=1250, low=1000, high=1500, url=PAGE, number_in_quote="15,000",
                   quote="The average rent of a small shop was £15,000 a year in 2019.", how="yearly / 12"), **change}


def seen(page=TEXT):
    box = WorkerBox(["rent"], read=lambda url: page)
    box.pages_seen, box.pages_text = PAGE, TEXT
    return box


def test_a_good_report_is_accepted_and_small_copy_differences_are_fine():
    box = seen()
    box.report([answer(quote="the average  rent of a small shop was **£15,000** a year")])
    assert box.answers[0]["value"] == 1250 and box.answers[0]["check"] == ON_PAGE
    assert "small shop" in box.answers[0]["page_text"]


@pytest.mark.parametrize("change, text", [
    ({"quote": "The average rent of a big shop was £15,000 a year"}, "not in the text"),
    ({"number_in_quote": "18,000"}, "written in the quote"),
    ({"number_in_quote": "a year"}, "written in the quote"),
    ({"url": "https://example.org/other"}, "url was not"),
    ({"low": 1300}, "low <= value"),
    ({"fact": "salary"}, "exactly one answer"),
    ({"match": "close"}, "what is not the same"),
])
def test_a_bad_report_goes_back_to_the_worker(change, text):
    box = seen()
    with pytest.raises(ValueError, match=text):
        box.report([answer(**change)])
    assert box.answers is None


def test_not_found_is_an_honest_answer():
    box = seen()
    box.report([answer(match="no", value=0, low=0, high=0, url="", quote="", number_in_quote="", how="tried 6 pages")])
    assert box.answers[0]["match"] == "no" and "check" not in box.answers[0]


def test_a_number_that_only_the_page_reader_wrote_is_marked():
    # it happened in the first real run: the "quote" was a sentence of the LLM that reads pages
    for page, check in (("Rents are high. See the chart.", NOT_ON_PAGE), (None, UNREADABLE)):
        box = seen(page)
        box.report([answer()])
        assert box.answers[0]["check"] == check


def test_a_long_fact_name_is_repaired():
    box = seen()
    box.report([answer(fact="rent, 2019-01: yearly rent of a small shop")])
    assert box.answers[0]["fact"] == "rent"


def test_a_worker_sees_the_text_of_pages_and_uses_the_small_model():
    box = WorkerBox(["rent"], read=lambda url: TEXT)

    async def fake(prompt, options):
        assert options.model == WORKER_MODEL and len(options.allowed_tools) == 3  # two web tools and report
        yield AssistantMessage(content=[ToolUseBlock(id="1", name="WebFetch", input={"url": PAGE})], model="m")
        yield UserMessage(content=[ToolResultBlock("1", [{"type": "text", "text": TEXT}])])
        box.run("report", {"answers": [answer()]})
        yield done(result="done")
    asyncio.run(run_local("task", box, ask=fake, show=lambda *_: None, system=WORKER_SYSTEM, tools=[REPORT], model=WORKER_MODEL))
    assert box.answers


def boss(worker, **facts):
    box = TeamToolbox(ask=None, worker=worker, show=lambda *_: None, read=lambda url: TEXT)
    wide = {n: replace(f, low=f.value * 0.5, high=f.value * 1.5, kind="guess") for n, f in gold_facts().items()}
    box.facts = {**wide, **facts}
    return box


def finds(calls, dollars=0.02, **change):
    async def worker(name, task, facts, log, show):
        calls.append((name, task, facts))
        return [answer(fact=f, **{"check": ON_PAGE, "page_text": TEXT, **change}) for f in facts], dollars, ""
    return worker


def send(box, *names):
    return box.run("send_workers", {"tasks": [{"input": n, "question": "How much?"} for n in names]})


def test_only_guesses_that_move_the_answer_get_a_worker(monkeypatch):
    calls = []
    box = boss(finds(calls))
    listed = [r["input"] for r in box.run("run_model", copy.deepcopy(EXAMPLE))["ask_workers_about"]]
    assert listed and set(listed) < {x["name"] for x in EXAMPLE["inputs"]}
    with pytest.raises(ValueError, match="moves the answer"):
        send(box, "invented")
    with pytest.raises(ValueError, match="one task for each"):
        send(box, listed[0], listed[0])
    monkeypatch.setattr(team, "PER_ROUND", 0)
    with pytest.raises(ValueError, match="too many workers"):
        send(box, listed[0])
    assert not calls and not box.rounds  # a refused call costs nothing


def test_rounds_get_smaller_and_stop():
    calls = []
    box = boss(finds(calls))
    listed = [r["input"] for r in box.run("run_model", copy.deepcopy(EXAMPLE))["ask_workers_about"]]
    got = send(box, listed[0])
    assert got["reports"][0]["answers"] and "unit" in calls[0][1] and box.worker_dollars == 0.02
    name = calls[0][2][0]
    old = box.facts[name]
    box.save_fact(**{**vars(old), "kind": "source", "url": PAGE, "number_on_page": "15,000"})  # allowed: a worker really saw this page
    after = [r["input"] for r in box.run("run_again", {})["ask_workers_about"]]
    assert listed[0] not in after and len(after) < len(listed)
    with pytest.raises(ValueError, match="already asked"):
        send(box, listed[0])
    while after:  # the other workers find nothing useful, but nobody is asked twice, so this must end
        send(box, *after)
        after = [r["input"] for r in box.run("run_again", {})["ask_workers_about"]]
    assert box.rounds and sum(box.rounds) == len(calls)


@pytest.mark.parametrize("change", [{"match": "close", "difference": "no year"}, {"check": NOT_ON_PAGE}, {"check": UNREADABLE}])
def test_a_weak_number_reaches_the_boss_but_only_as_a_guess(change):
    calls = []
    box = boss(finds(calls, **change))
    listed = [r["input"] for r in box.run("run_model", copy.deepcopy(EXAMPLE))["ask_workers_about"]]
    assert send(box, listed[0])["reports"][0]["answers"][0]["value"] == 1250
    old = vars(box.facts[calls[0][2][0]])
    with pytest.raises(ValueError, match="use kind 'guess'"):
        box.save_fact(**{**old, "kind": "source", "url": PAGE, "number_on_page": "15,000"})
    box.save_fact(**{**old, "note": f"close number from {PAGE}"})


def test_a_proven_page_counts_only_for_its_own_fact():
    calls = []
    box = boss(finds(calls))
    listed = [r["input"] for r in box.run("run_model", copy.deepcopy(EXAMPLE))["ask_workers_about"]]
    send(box, listed[0])
    old = vars(box.facts[calls[0][2][0]])
    box.save_fact(**{**old, "kind": "source", "url": PAGE, "number_on_page": "15,000"})
    with pytest.raises(ValueError, match="search results"):
        box.save_fact(**{**old, "name": "other", "kind": "source", "url": PAGE, "number_on_page": "15,000"})


def stop(box):
    """Ask the real hook in the real options, as Claude Code does when the agent wants to finish."""
    hook = options(box, 5, 1.0, show=lambda *_: None).hooks["Stop"][0].hooks[0]
    return asyncio.run(hook({"hook_event_name": "Stop", "stop_hook_active": False}, None, {"signal": None}))


def test_the_boss_cannot_finish_before_it_answers_for_the_top_guesses():
    box = boss(finds([]))
    assert stop(box) == {}  # no model, for example an honest refusal
    owed = box.run("run_model", copy.deepcopy(EXAMPLE))["before_the_verdict"]
    assert 2 <= len(owed) <= team.MUST
    no = stop(box)
    assert no["decision"] == "block" and owed[0] in no["reason"]
    assert send(box, owed[0])["before_the_verdict"] == owed[1:]
    left = box.run("skip_workers", {"reasons": [{"input": n, "why": "only this person can know"} for n in owed[1:]]})
    assert left["before_the_verdict"] == [] and stop(box) == {} and set(box.skipped) == set(owed[1:])
    again = box.run("run_again", {})
    assert not {r["input"] for r in again["ask_workers_about"]} & set(owed)  # the reasons are still valid


def test_new_numbers_must_be_used_before_the_end():
    calls = []
    box = boss(finds(calls))
    owed = box.run("run_model", copy.deepcopy(EXAMPLE))["before_the_verdict"]
    send(box, *owed)
    old = vars(box.facts[calls[0][2][0]])
    box.save_fact(**{**old, "value": old["value"] * 1.1})
    assert "run_again" in stop(box)["reason"]
    box.run("run_again", {})
    assert "changed after" not in stop(box).get("reason", "")


def test_the_review_does_not_get_lost_behind_the_workers():
    # it happened in the third real run: the boss did the worker step and never came back to the review
    box = boss(finds([]))
    box.reviewer = lambda text: "1. You forgot taxes."
    owed = box.run("run_model", copy.deepcopy(EXAMPLE))["before_the_verdict"]
    assert "review" in stop(box)["reason"] and owed[0] in stop(box)["reason"]
    box.run("skip_workers", {"reasons": [{"input": n, "why": "only this person can know"} for n in owed]})
    assert "review" in stop(box)["reason"]
    box.run("answer_review", {"answers": [{"point": 1, "answer": "not_changed", "parts": [], "why": "gold has no tax here"}]})
    assert box.missing() == ""


def test_a_reason_must_be_a_reason():
    box = boss(None)
    owed = box.run("run_model", copy.deepcopy(EXAMPLE))["before_the_verdict"]
    for name, why in ((owed[0], "hard"), ("invented", "only this person can know")):
        with pytest.raises(ValueError):
            box.run("skip_workers", {"reasons": [{"input": name, "why": why}]})
    assert not box.skipped


def test_reminders_end_because_a_loop_costs_money():
    box = boss(None)
    box.run("run_model", copy.deepcopy(EXAMPLE))
    answers = [stop(box) for _ in range(REMINDERS + 1)]
    assert all(answers[:-1]) and answers[-1] == {}


def test_other_agents_have_no_stop_hook():
    assert options(WorkerBox(["rent"]), 5, 1.0).hooks is None


def test_a_lost_worker_does_not_stop_the_boss():
    async def lost(name, task, facts, log, show):
        return None, 0.15, "RuntimeError: too expensive"
    box = boss(lost)
    listed = [r["input"] for r in box.run("run_model", copy.deepcopy(EXAMPLE))["ask_workers_about"]]
    got = send(box, listed[0])
    assert got["reports"][0]["failed"] == "RuntimeError: too expensive" and box.worker_dollars == 0.15


def test_the_boss_knows_its_team():
    assert "send_workers" in team_system() and "ask_workers_about" in team_system()
    assert {"send_workers", "skip_workers", "run_again", "run_model"} <= {t["name"] for t in team_tools()}
    with pytest.raises(ValueError, match="no model yet"):
        boss(None).run("run_again", {})
