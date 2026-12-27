"""The SDK is replaced by prepared messages, so these tests do not use your Claude plan."""
import asyncio

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, ToolResultBlock, ToolUseBlock, UserMessage

from regret.local import run_local, wrap
from regret.tools import TOOLS, Toolbox
from tests.test_agent import fact

GOOD, FAILED, OTHER, FORBIDDEN = "https://a.ru/1", "https://b.ru/2", "https://c.ru/3", "https://d.ru/4"


def done(subtype="success", **kw):
    return ResultMessage(subtype=subtype, duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="s", **kw)


def play(messages, box):
    async def fake(prompt, options):
        assert options.tools == ["WebSearch", "WebFetch"] and options.permission_mode == "dontAsk"
        for m in messages:
            yield m
    return asyncio.run(run_local("regret", box, ask=fake, show=lambda *_: None))


def test_only_searched_and_opened_pages_count_as_seen():
    box = Toolbox()
    use = lambda id, name, **x: ToolUseBlock(id=id, name=name, input=x)
    answer = play([
        AssistantMessage(content=[use("1", "WebSearch", query="q"), use("2", "WebFetch", url=FAILED),
                                  use("3", "mcp__regret__ask_user", question="?"),
                                  use("4", "WebFetch", url=FORBIDDEN)], model="m"),
        UserMessage(content=[ToolResultBlock("1", f"Links: {GOOD}"), ToolResultBlock("2", "404", is_error=True),
                             ToolResultBlock("3", OTHER), ToolResultBlock("4", "The server returned HTTP 403 Forbidden.")]),
        done(result="verdict")], box)
    assert answer == "verdict"
    box.save_fact(**fact("ok", 1, kind="source", url=GOOD))
    for url in (FAILED, OTHER, FORBIDDEN):
        with pytest.raises(ValueError, match="not in your search"):
            box.save_fact(**fact("bad", 1, kind="source", url=url))


def test_limit_is_an_error_not_an_answer():
    with pytest.raises(RuntimeError, match="error_max_turns"):
        play([done("error_max_turns")], Toolbox())


def test_tool_errors_go_back_to_the_model():
    save = next(t for t in TOOLS if t["name"] == "save_fact")
    got = asyncio.run(wrap(save, Toolbox()).handler(fact("p", 5, kind="source", url=GOOD)))
    assert got["is_error"] and "not in your search" in got["content"][0]["text"]


def test_the_cost_is_known_when_the_money_is_finished():
    # it happened in a real run: $0.31 was saved instead of about $2.80
    box = Toolbox(ask=None)

    async def fake(prompt, options):
        yield done("error_max_budget_usd", total_cost_usd=2.51)
        raise RuntimeError("Reached maximum budget ($2.5)")
    with pytest.raises(RuntimeError, match="maximum budget"):
        asyncio.run(run_local("cafe", box, ask=fake, show=lambda *_: None))
    assert box.dollars == 2.51
