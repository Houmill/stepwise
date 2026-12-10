"""Experiment 6 without a key: a fake client stands in for the API. Live runs record every decision with the usage
of every response; replay with no key and no network reproduces them exactly; printed totals equal the recorded
usage; the turn cap and a refusal fall back deterministically and are recorded; the cost rails hold."""

import json
import socket
from types import SimpleNamespace as NS

import pytest

from eval import sample
from stepwise.agent.cost import cost, load_prices, recorded_usages, totals, usage_of
from stepwise.agent.llm import LLMAgent


class FakeClient:
    """Answers like the Messages API: first a read tool, then a proposal. Usage numbers are made up but distinct."""

    def __init__(self, never_propose=False, refuse=False):
        self.calls = 0
        self.never_propose = never_propose
        self.refuse = refuse
        self.beta = NS(messages=NS(create=self.create))
        self.requests = []

    def create(self, **kw):
        self.calls += 1
        self.requests.append(kw)
        names = {t["name"] for t in kw["tools"]}
        usage = NS(input_tokens=100 + self.calls, output_tokens=40 + self.calls % 7,
                   cache_creation_input_tokens=900 if self.calls == 1 else 0,
                   cache_read_input_tokens=0 if self.calls == 1 else 900)
        if self.refuse:
            return NS(content=[], stop_reason="refusal", usage=usage, model=kw["model"])
        first = len(kw["messages"]) == 1
        if self.never_propose or first:
            name = "get_catalog" if self.never_propose else (
                "get_root_cause" if "get_root_cause" in names else "get_recent_attempts")
            block = NS(type="tool_use", name=name, input={}, id=f"t{self.calls}")
        elif "get_root_cause" in names:
            block = NS(type="tool_use", name="propose_problem", id=f"t{self.calls}",
                       input={"procedure": "subtraction", "constraints": {"needs_regroup": "one"},
                              "target_skill": "sub_regroup", "rationale": "fake"})
        else:
            block = NS(type="tool_use", name="propose_problem", id=f"t{self.calls}",
                       input={"procedure": "long_division", "constraints": {}, "rationale": "fake"})
        return NS(content=[block], stop_reason="tool_use", usage=usage, model=kw["model"])


MODEL = "claude-haiku-5-5"


def test_live_then_replay_without_key_or_network(tmp_path, monkeypatch, capsys):
    client = FakeClient()
    live = sample.run_student("dev-18", "live", MODEL, budget=5, root=tmp_path, client=client)
    req = client.requests[0]
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"} and req["cache_control"] == {"type": "ephemeral"}
    for kind in sample.KINDS:
        recs = [json.loads(l) for l in sample.rec_path(MODEL, "dev-18", kind, tmp_path).read_text().splitlines()]
        assert len(recs) >= 4 and all(r["meta"]["usage"] for r in recs)

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    def no_network(*a, **k):
        raise OSError("network disabled in this test")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    replay = sample.run_student("dev-18", "recorded", MODEL, budget=5, root=tmp_path)
    for kind in sample.KINDS:
        a, b = live["agents"][kind], replay["agents"][kind]
        assert [vars(s) for s in a["result"].steps] == [vars(s) for s in b["result"].steps]
        assert b["diverged"] == 0 and a["totals"] == b["totals"]
        assert "RECORDED replay" in b["label"]
    # the printed totals are the sum of the usage in the recordings
    all_usage = [u for k in sample.KINDS for u in recorded_usages(sample.rec_path(MODEL, "dev-18", k, tmp_path))]
    assert len(all_usage) == client.calls
    assert sample.spent(MODEL, tmp_path) == totals(all_usage)
    assert sample.main(["--recorded", "--students", "dev-18", "--model", MODEL, "--budget", "5"], root=tmp_path) == 0
    out = capsys.readouterr().out
    assert f"input {sum(u['input_tokens'] for u in all_usage):,}" in out
    assert "not a measurement" in out


def test_turn_cap_and_refusal_fall_back_and_are_recorded():
    view = NS(alias="dev-18", get_catalog=lambda: [])
    a = LLMAgent("graph", model=MODEL, max_turns=3, client=FakeClient(never_propose=True))
    d = a.decide(view)
    assert d.procedure == "long_division" and d.meta["turn_cap"] and len(d.meta["usage"]) == 3
    d = LLMAgent("graph", model=MODEL, client=FakeClient(refuse=True)).decide(view)
    assert d.meta["refusal"] and d.rationale.startswith("fallback")


def test_cost_and_prices():
    p = load_prices()
    assert p["read_on"] and set(p["models"]) >= {"claude-sonnet-5-5", "claude-haiku-5-5"}
    u = usage_of({"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000,
                  "cache_read_input_tokens": 1_000_000}, "claude-sonnet-5-5")
    assert cost([u]) == pytest.approx(2.0 + 10.0 + 2.5 + 0.10)
    with pytest.raises(KeyError):
        cost([usage_of({}, "claude-unknown-1")])


def test_rails(tmp_path, capsys):
    assert sample.main(["--live", "--students", "dev-28", "--model", MODEL], client=FakeClient(), root=tmp_path) == 2
    assert "dev-18 runs alone first" in capsys.readouterr().err
    assert sample.main(["--live", "--students", "dev-18", "--model", MODEL, "--budget", "3"],
                       client=FakeClient(), root=tmp_path) == 0
    out = capsys.readouterr().out
    assert "Extrapolation: 5 students left" in out
    assert sample.main(["--live", "--students", "dev-18", "--model", MODEL], client=FakeClient(), root=tmp_path) == 2
    assert "refusing to overwrite" in capsys.readouterr().err
    assert sample.main(["--live", "--students", "dev-28", "--model", MODEL, "--limit", "0", "--budget", "3"],
                       client=FakeClient(), root=tmp_path) == 3
    assert "STOP" in capsys.readouterr().out


def test_limit_is_checked_before_every_request(tmp_path, capsys):
    # the limit is reached in the middle of a student: no further request is sent
    client = FakeClient()
    assert sample.main(["--live", "--students", "dev-18", "--model", MODEL, "--limit", "0.0001", "--budget", "3"],
                       client=client, root=tmp_path) == 3
    assert "STOP during dev-18" in capsys.readouterr().out
    assert client.calls == 1


def test_final_answers_agent_cannot_name_a_skill():
    from stepwise.agent.llm import BASELINE_TOOLS, GRAPH_TOOLS
    prop = {t["name"]: t for t in BASELINE_TOOLS}["propose_problem"]
    assert "target_skill" not in prop["input_schema"]["properties"]
    assert "target_skill" in {t["name"]: t for t in GRAPH_TOOLS}["propose_problem"]["input_schema"]["properties"]
