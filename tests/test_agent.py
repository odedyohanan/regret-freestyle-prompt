"""The LLM is replaced by a small local server with prepared answers. So the tests are free and always the same,
but the real Anthropic library still builds the requests and reads the answers."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest

from regret.agent import run_agent
from regret.tools import Toolbox

URL = "https://example.org/prices"


@pytest.fixture
def fake():
    script, requests = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            stop, content = script.pop(0) if len(script) > 1 else script[0]
            body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
                               "stop_reason": stop, "stop_sequence": None, "content": content,
                               "usage": {"input_tokens": 1000, "output_tokens": 100}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = anthropic.Anthropic(api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0)
    yield client, script, requests
    server.shutdown()


def call(name, id="t1", /, **args):
    return {"type": "tool_use", "id": id, "name": name, "input": args}


def text(value):
    return {"type": "text", "text": value}


def fact(name, value, month="2018-12", kind="guess", url="", unit="RUB", low=None, high=None):
    return dict(name=name, value=value, low=low or value, high=high or value, unit=unit, month=month, kind=kind, url=url, note="")


def go(fake, script, **kw):
    client, answers, requests = fake
    answers.extend(script)
    box = kw.pop("box", None) or Toolbox(ask=lambda q: "1.5 million")
    return run_agent("regret", box, client=client, show=lambda *_: None, **kw), box, requests


def test_tool_results_go_back_to_the_model(fake):
    answer, _, requests = go(fake, [("tool_use", [call("ask_user", "a", question="Savings?"),
                                                  call("save_fact", "b", **fact("x", 5))]),
                                    ("end_turn", [text("done")])])
    assert answer == "done"
    last = requests[1]["messages"][-1]
    assert [r["tool_use_id"] for r in last["content"]] == ["a", "b"]
    assert "1.5 million" in last["content"][0]["content"]


def test_error_is_sent_to_the_model_and_the_loop_continues(fake):
    answer, box, requests = go(fake, [("tool_use", [call("save_fact", **fact("p", 5, kind="source", url=URL))]),
                                      ("end_turn", [text("ok")])])
    result = requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "not in your search results" in result["content"]
    assert answer == "ok" and not box.facts


def test_url_from_a_real_search_is_accepted(fake):
    search = [{"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "q"}},
              {"type": "web_search_tool_result", "tool_use_id": "s1", "content": [
                  {"type": "web_search_result", "url": URL, "title": "t", "encrypted_content": "x", "page_age": None}]}]
    _, box, _ = go(fake, [("pause_turn", search), ("tool_use", [call("save_fact", **fact("p", 5, kind="source", url=URL))]),
                          ("end_turn", [text("ok")])])
    assert box.facts["p"].url == URL


def test_limits_stop_the_loop(fake):
    endless = [("tool_use", [call("ask_user", question="again?")])]
    with pytest.raises(RuntimeError, match="after 3 turns"):
        go(fake, endless, max_turns=3)
    with pytest.raises(RuntimeError, match="spent"):
        go(fake, endless, max_dollars=0.001)


def test_other_stop_reasons_never_run_tools(fake):
    box = Toolbox(ask=lambda q: pytest.fail("the tool must not run"))
    with pytest.raises(RuntimeError, match="max_tokens"):
        go(fake, [("max_tokens", [call("ask_user", question="?")])], box=box)


def home(label, buy):
    return dict(label=label, city="Питер", buy=buy, price_m2_facts=["p18", "p20"], rent_facts=["rent"],
                salary_facts=["salary"], mortgage_rate_facts=["rate"], refinance=False,
                fixed_years=0, buying_costs=0, fees_facts=[], repairs_facts=["repairs"])


SIM = dict(first=home("2018", "2018-12"), second=home("2020", "2020-12"), end="2026-11", savings=1_500_000,
           area_m2=40, salary_factor=1.3, spend_share=0.45, extra_share=0.5, savings_rate=0.06, loan_months=216, country="RU")


def filled(tmp_path=None):
    box = Toolbox(picture=tmp_path / "lives.png" if tmp_path else None)
    for f in (fact("p18", 114_047), fact("p20", 149_973, "2020-12"), fact("rent", 21_000), fact("salary", 60_000),
              fact("rate", 0.09, unit="share"), fact("repairs", 2_000)):
        box.save_fact(**f)
    return box


def test_full_run_with_simulation_and_picture(fake, tmp_path):
    answer, box, requests = go(fake, [("tool_use", [call("simulate_homes", **SIM)]), ("end_turn", [text("verdict")])],
                               box=filled(tmp_path), log=tmp_path / "log.jsonl")
    result = json.loads(requests[1]["messages"][-1]["content"][0]["content"])
    assert answer == "verdict" and "paths" not in result
    assert result["lives"][0]["chance_repaid_at_least"]["half"] > result["lives"][1]["chance_repaid_at_least"]["half"]
    assert (tmp_path / "lives.png").stat().st_size > 10_000
    assert len((tmp_path / "log.jsonl").read_text().splitlines()) == 3


def test_simulation_refuses_unknown_facts_and_mixed_units():
    box = filled()
    with pytest.raises(ValueError, match="no saved fact"):
        box.simulate_homes(**{**SIM, "first": {**SIM["first"], "rent_facts": ["invented"]}})
    box.save_fact(**fact("p20", 2_000, "2020-12", unit="USD"))
    with pytest.raises(ValueError, match="different units"):
        box.simulate_homes(**SIM)


def test_owner_costs_are_required_and_monthly():
    box = filled()
    with pytest.raises(ValueError, match="every owner pays"):
        box.simulate_homes(**{**SIM, "first": {**SIM["first"], "repairs_facts": []}})
    box.save_fact(**fact("fees", 24_000, unit="RUB per year"))
    with pytest.raises(ValueError, match="per month"):
        box.simulate_homes(**{**SIM, "first": {**SIM["first"], "fees_facts": ["fees"]}})


def test_rate_in_percent_is_refused():
    with pytest.raises(ValueError, match="0.0989"):
        Toolbox().save_fact(**fact("mortgage_rate_2018", 9.89))


def test_admission_with_saved_facts():
    box = Toolbox()
    box.save_fact(**fact("me", 277))
    box.save_fact(**fact("msu", 280, low=275, high=285))
    x = dict(label="МГУ", score_fact="me", cutoff_fact="msu", percentile=None, competition_fact=None,
             applications_per_person=1, happened=False, offer_rate_fact=None)
    got = box.simulate_admissions(x, {**x, "label": "СПбГУ", "score_fact": None, "cutoff_fact": None, "happened": True})
    assert got["lives"][1]["chance_admitted"] == 1 and got["chance_only_first"] == 0
    # By hand: one sigma is 10 / 3.29 = 3.04 points, so P(Z > 3 / 3.04) = 0.162
    assert got["lives"][0]["chance_admitted"] == pytest.approx(0.162, abs=0.006)


def test_a_log_does_not_show_the_home_folder(tmp_path):
    from pathlib import Path
    from regret.agent import write_log
    home = str(Path.home())
    write_log(tmp_path / "a.jsonl", {"block": f"saved to {home}/.claude/projects/{home.replace('/', '-')}-code/a.pdf"})
    text = (tmp_path / "a.jsonl").read_text(encoding="utf-8")
    assert "saved to ~/.claude/projects/-home-code/a.pdf" in text and home not in text
