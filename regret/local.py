"""The same agent, run by the Claude Code on this computer. No API key: it uses your Claude Code sign-in.

Compare this file with agent.py. The loop is gone: the Claude Agent SDK runs it for us.
We only give it a prompt, tools and limits, and then watch the messages.
"""
import asyncio
import json

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, HookMatcher, ResultMessage, ToolResultBlock, ToolUseBlock,
                              UserMessage, create_sdk_mcp_server, query, tool)

from .agent import MODEL, SYSTEM, short, write_log
from .tools import TOOLS, Toolbox

WEB = ["WebSearch", "WebFetch"]


def wrap(spec: dict, toolbox: Toolbox):
    """Turn one of our tools into the form the SDK wants."""
    @tool(spec["name"], spec["description"], spec["input_schema"])
    async def run(args):
        try:  # in a thread, because ask_user waits for the keyboard
            answer, failed = await asyncio.to_thread(toolbox.run, spec["name"], args), False
        except (ValueError, TypeError, KeyError) as error:
            answer, failed = {"error": str(error)}, True
        return {"content": [{"type": "text", "text": json.dumps(answer, ensure_ascii=False)}], "is_error": failed}
    return run


def before_end(toolbox, show=print):
    """A "Stop hook": Claude Code calls it when the agent wants to finish. The toolbox can answer "no, first do this"."""
    async def check(event, tool_use_id, context):
        missing = toolbox.unfinished()
        if not missing:
            return {}
        show(f"  not finished yet: {short(missing)}")
        return {"decision": "block", "reason": missing}
    return check


def options(toolbox: Toolbox, max_turns: int, max_dollars: float, system=SYSTEM, tools=TOOLS, model=MODEL,
            show=print) -> ClaudeAgentOptions:
    ours = [t for t in tools if "input_schema" in t]  # web tools are already inside Claude Code
    return ClaudeAgentOptions(
        model=model, effort="medium", system_prompt=system,
        tools=WEB,                       # nothing else: no Bash, no access to your files
        mcp_servers={"regret": create_sdk_mcp_server("regret", tools=[wrap(t, toolbox) for t in ours])},
        allowed_tools=WEB + [f"mcp__regret__{t['name']}" for t in ours],
        permission_mode="dontAsk",       # everything not in the list above is refused
        setting_sources=[], strict_mcp_config=True,  # ignore your personal Claude Code settings and servers
        env={"ENABLE_TOOL_SEARCH": "false"},         # show all our tools to the model at once
        max_turns=max_turns, max_budget_usd=max_dollars,
        hooks={"Stop": [HookMatcher(hooks=[before_end(toolbox, show)])]} if hasattr(toolbox, "unfinished") else None,
    )


def text_of(content) -> str:
    """A tool result is a text, or a list of parts."""
    return content if isinstance(content, str) else "\n".join(p.get("text", "") for p in content or [])


async def run_local(regret: str, toolbox: Toolbox, max_turns=40, max_dollars=3.0, log=None, show=print, ask=query,
                    system=SYSTEM, tools=TOOLS, model=MODEL) -> str:
    searches, fetched, end = set(), {}, None
    async for message in ask(prompt=regret, options=options(toolbox, max_turns, max_dollars, system, tools, model, show)):
        if isinstance(message, (AssistantMessage, UserMessage)) and isinstance(message.content, list):
            for block in message.content:
                write_log(log, {"from": type(message).__name__, "block": block})
                if isinstance(block, ToolUseBlock):
                    show(f"  {block.name.removeprefix('mcp__regret__')}: {short(block.input)}")
                    if block.name == "WebSearch":
                        searches.add(block.id)
                    if block.name == "WebFetch":
                        fetched[block.id] = block.input.get("url", "")
                elif isinstance(block, ToolResultBlock) and not block.is_error:
                    if str(block.content).startswith("The server returned HTTP"):
                        continue  # Claude Code does not mark "403 Forbidden" as an error
                    # save_fact accepts only urls that a search returned or that were really opened
                    if block.tool_use_id in fetched or block.tool_use_id in searches:
                        toolbox.pages_text += "\n" + text_of(block.content)
                    if block.tool_use_id in fetched:
                        toolbox.pages_seen += " " + fetched[block.tool_use_id]
                    elif block.tool_use_id in searches:
                        toolbox.pages_seen += " " + str(block.content)
        elif isinstance(message, ResultMessage):
            end = message  # do not return here: the SDK must close its process first
            toolbox.dollars = end.total_cost_usd or 0  # save it now: after a reached limit the SDK raises an error
    if end is None:
        raise RuntimeError("the agent ended without an answer")
    show(f"  {end.num_turns} turns, about ${end.total_cost_usd or 0:.2f} at API prices")
    for name, used in (end.model_usage or {}).items():  # page reading can use another, smaller model
        show(f"    {name}: about ${used['costUSD']:.2f}")
    if end.is_error or end.subtype != "success":
        raise RuntimeError(f"the agent stopped: {end.subtype} {end.errors or end.result or ''}")
    return end.result or ""
