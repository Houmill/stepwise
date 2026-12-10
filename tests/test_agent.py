"""Agent: validator, read-only tools, policies, session loop, recorded replay."""

import json

import pytest

from stepwise.agent.llm import Recorder, RecordedAgent
from stepwise.agent.policies import BaselineRulesPolicy, GraphRulesPolicy
from stepwise.agent.session import run_session
from stepwise.agent.tools import BaselineView, GraphView
from stepwise.agent.validator import Decision, validate
from stepwise.graph.store import open_store, run_query
from stepwise.synth.generator import load_truths

from conftest import alias_of


@pytest.fixture
def single_gap(store_copy):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        yield c




@pytest.mark.parametrize("decision,reason", [
    (Decision("long_divison", {}, None, ""), "unknown procedure"),
    (Decision("subtraction", {"carry": True}, None, ""), "unknown constraint"),
    (Decision("subtraction", {"digits": 7}, None, ""), "not in"),
    (Decision("long_division", {"tables": [11]}, None, ""), "outside"),
    (Decision("subtraction", {}, "sub_regroupp", ""), "unknown skill"),
    (Decision("subtraction", {}, "mult_facts_high", ""), "does not exercise"),
    (Decision("subtraction", ["digits"], None, ""), "must be an object"),
    # Python's True == 1 and 2.0 == 2 must not let a wrong type through, nor crash the session
    (Decision("long_division", {"quotient_digits": True}, None, ""), "not in"),
    (Decision("multiplication", {"multiplicand_digits": 2.0}, None, ""), "not in"),
    (Decision("long_division", {"tables": [7.0]}, None, ""), "outside"),
    (Decision("subtraction", {}, {"a": 1}, ""), "must be a skill id"),
])
def test_validator_rejects(single_gap, decision, reason):
    v = validate(single_gap, alias_of(single_gap), decision)
    assert not v.accepted and reason in v.reason


def test_validator_accepts_and_never_repeats(single_gap):
    seen = {r["id"] for r in single_gap.execute(
        "MATCH (:Student {alias: $a})-[:MADE]->(:Attempt)-[:ON]->(p:Problem) RETURN p.id AS id", {"a": alias_of(single_gap)})}
    v = validate(single_gap, alias_of(single_gap), Decision("subtraction", {"needs_regroup": "several"}, "sub_regroup", "x"))
    assert v.accepted and v.problem.feature_dict()["needs_regroup"] == "several" and v.problem.id not in seen


def test_validator_limits_difficulty_jumps(mem):
    from stepwise.graph.schema import load_vocabulary
    load_vocabulary(mem)
    # no history: 4-digit subtraction with regrouping is level 5, entry level is 3, so at most 4
    v = validate(mem, "new", Decision("subtraction", {"digits": 4, "needs_regroup": "several"}, None, ""))
    assert not v.accepted and "difficulty" in v.reason
    assert validate(mem, "new", Decision("subtraction", {"digits": 3, "needs_regroup": "several"}, None, "")).accepted


def test_tools_are_scoped(single_gap):
    g = GraphView(single_gap, alias_of(single_gap))
    rc = g.get_root_cause()
    assert rc["causes"][0]["skill"] == "sub_regroup"
    assert rc["causes"][0]["evidence"]
    b = BaselineView(single_gap, alias_of(single_gap))
    assert not hasattr(b, "get_root_cause") and not hasattr(b, "get_mastery_summary")
    assert all("skills_used" not in p for p in b.get_catalog())
    assert set(b.get_recent_attempts()[0]) == {"at", "procedure", "operands", "final_correct"}


def test_graph_policy_switches_procedure_baseline_does_not(single_gap):
    d = GraphRulesPolicy().decide(GraphView(single_gap, alias_of(single_gap)))
    assert d.procedure == "subtraction" and d.target_skill == "sub_regroup"
    assert validate(single_gap, alias_of(single_gap), d).accepted
    b = BaselineRulesPolicy().decide(BaselineView(single_gap, alias_of(single_gap)))
    assert b.target_skill is None


def test_session_writes_proposals_and_replays(tmp_path):
    truth = [t for t in load_truths("dev") if t.alias == "dev-11"][0]
    rec = tmp_path / "rec.jsonl"
    with open_store(":memory:") as c:
        r1 = run_session(c, truth, GraphRulesPolicy(), budget=6, recorder=Recorder(rec, "graph-rules"))
        audit = run_query(c, "proposal_audit", {"alias": "dev-11"})
    assert len(audit) == 5 and all(a["accepted"] and a["attempt"] for a in audit)
    assert all(a["target_skill"] for a in audit)
    assert len(rec.read_text().splitlines()) == 5
    replay = RecordedAgent(rec, "graph", "replay")
    with open_store(":memory:") as c:
        r2 = run_session(c, truth, replay, budget=6)
    assert [s.problem for s in r1.steps] == [s.problem for s in r2.steps]
    assert replay.diverged == 0


def test_a_stale_recording_stops_the_policy_comparison(tmp_path, monkeypatch):
    # dev-11's recorded decisions replayed for dev-18 see a different graph: the comparison must refuse it
    from eval import agents
    truth = [t for t in load_truths("dev") if t.alias == "dev-11"][0]
    rec = tmp_path / "eval-dev-sub" / "llm-graph" / "dev-18.jsonl"
    with open_store(":memory:") as c:
        run_session(c, truth, GraphRulesPolicy(), budget=24, recorder=Recorder(rec, "graph-rules"))
    monkeypatch.setattr(agents, "RECORDED", tmp_path)
    monkeypatch.setattr(agents, "load_truths", lambda split: [t for t in load_truths("dev") if t.alias == "dev-18"])
    with pytest.raises(SystemExit, match="stale"):
        agents.run_agents("dev-sub", recorded=True)


def test_rejected_proposal_is_recorded(tmp_path):
    class Bad:
        name, view_kind, label = "bad", "graph", "always invalid"

        def decide(self, view, feedback=None, attempt=0):
            return Decision("subtraction", {"digits": 9}, None, "bad")

    truth = [t for t in load_truths("dev") if t.alias == "dev-11"][0]
    with open_store(":memory:") as c:
        res = run_session(c, truth, Bad(), budget=2)
        audit = run_query(c, "proposal_audit", {"alias": "dev-11"})
    assert res.rejections == 3 and res.fallbacks == 1
    assert len(audit) == 3 and not any(a["accepted"] for a in audit) and all(a["reject_reason"] for a in audit)


class _View:
    """A fixed graph view: no root cause, the given sub-skill evidence."""

    def __init__(self, mastery):
        self.mastery = mastery

    def get_root_cause(self):
        return {"causes": [], "not_enough_evidence": [], "struggling": [], "developing_beneath": []}

    def get_mastery_summary(self):
        return [{"skill": s, "whole_procedure": False, "status": st, "opportunities": n, "accuracy": acc}
                for s, (st, n, acc) in self.mastery.items()]


def test_graph_policy_probes_an_untested_skill_when_nothing_is_weak():
    view = _View({"mult_facts_low": ("developing", 12, 0.75), "sub_regroup": ("mastered", 12, 1.0),
                  "mult_carry": ("unknown", 0, None)})
    d = GraphRulesPolicy().decide(view)
    assert d.target_skill == "mult_carry" and d.procedure == "multiplication"
    assert "too little evidence" in d.rationale


def test_graph_policy_practises_a_clearly_weak_skill_before_exploring():
    view = _View({"mult_facts_low": ("developing", 12, 0.5), "mult_carry": ("unknown", 0, None)})
    assert GraphRulesPolicy().decide(view).target_skill == "mult_facts_low"
