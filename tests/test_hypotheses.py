"""Experiment 5a: the hypothesis loop. Probes are validated, outcomes come only from the fixed rule, writing or
resolving a hypothesis changes no mastery status, and the behaviour summary uses behavioural words only."""

import json

import pytest

from conftest import solve_events

from behaviour_synth import participant
from stepwise.agent.hypotheses import (TRAIT_WORDS, behaviour_summary, outcome_rule, resolve_hypothesis, wording_ok,
                                       write_hypothesis, _words)
from stepwise.agent.llm import RecordedAgent, Recorder
from stepwise.agent.policies import HypothesisRulesPolicy
from stepwise.agent.session import run_session
from stepwise.agent.tools import HypothesisView
from stepwise.agent.validator import Decision, validate_probe
from stepwise.graph.importer import import_events
from stepwise.graph.schema import load_vocabulary
from stepwise.graph.store import rows, run_query
from stepwise.procedures import get
from stepwise.rules.mastery import load_config
from stepwise.synth.generator import load_truths

DIV = get("long_division")


def divisions(alias, ops, wrong, n, start=0):
    out = []
    for i in range(start, start + n):
        out += solve_events(DIV, DIV.problem(ops), f"{alias}-a{i}", alias, minute=i, wrong=wrong)
    return out


@pytest.fixture
def q1(mem):
    load_vocabulary(mem)
    import_events(mem, divisions("q1", (53, 7), {2: "16"}, 3))     # sub_regroup wrong three times
    import_events(mem, divisions("q2", (97, 4), {}, 2))
    return mem


def wrong_entries(conn, alias):
    return [r["id"] for r in rows(conn, "MATCH (:Student {alias: $a})-[:MADE]->()-[:HAS_STEP]->()-[:HAS_ENTRY]->"
                                        "(e:Entry)-[:SHOWS]->() RETURN e.id AS id ORDER BY id", {"a": alias})]


def probe(basis, skill="sub_regroup", constraints=None):
    return Decision("subtraction", constraints if constraints is not None else {}, skill, "test", "t", basis=basis)


def test_validator_checks_skill_entries_and_constraints(q1):
    basis = wrong_entries(q1, "q1")
    assert len(basis) == 3
    assert validate_probe(q1, "q1", probe(basis)).accepted
    v = validate_probe(q1, "q1", probe(basis + ["q1-a9:e0"]))
    assert not v.accepted and "q1-a9:e0" in v.reason
    v = validate_probe(q1, "q1", probe(basis, skill="sub_teleport"))
    assert not v.accepted and "unknown skill" in v.reason
    assert validate_probe(q1, "q1", probe(basis, constraints={"needs_regroup": "one"})).accepted
    v = validate_probe(q1, "q1", probe(basis, constraints={"needs_regroup": "sideways"}))   # value outside the list
    assert not v.accepted
    v = validate_probe(q1, "q1", probe(basis, constraints={"colour": "red"}))             # name outside the list
    assert not v.accepted
    v = validate_probe(q1, "q1", probe([]))
    assert not v.accepted and "at least one entry" in v.reason
    v = validate_probe(q1, "q1", probe(basis, skill="mult_facts_low"))              # entries are about another skill
    assert not v.accepted and "not evidence on mult_facts_low" in v.reason
    trait = probe(basis)
    trait.rationale = "The student is careless with borrowing."
    v = validate_probe(q1, "q1", trait)
    assert not v.accepted and "careless" in v.reason
    other = [r["id"] for r in rows(q1, "MATCH (:Student {alias: 'q2'})-[:MADE]->()-[:HAS_STEP]->()-[:HAS_ENTRY]->(e) "
                                       "RETURN e.id AS id LIMIT 1")]
    v = validate_probe(q1, "q1", probe(other))      # another student's entry
    assert not v.accepted and "not found for this student" in v.reason


def test_outcome_rule():
    m = 0.60
    assert outcome_rule(5, 3, False, m) == "confirmed"          # 60% is at the threshold
    assert outcome_rule(5, 4, True, m) == "confirmed"           # a matching error type seen
    assert outcome_rule(5, 5, False, m) == "refuted"
    assert outcome_rule(5, 4, False, m) == "inconclusive"
    assert outcome_rule(0, 0, False, m) == "inconclusive"       # the probe never exercised the skill
    assert outcome_rule(0, 0, True, m) == "confirmed"


def mastery_snapshot(conn):
    return sorted(json.dumps(r, sort_keys=True, default=str) for r in rows(
        conn, "MATCH (n:Mastery) OPTIONAL MATCH (n)-[r]->(x) RETURN properties(n) AS p, type(r) AS t, x.id AS x"))


@pytest.mark.parametrize("wrong,expected", [({2: "16"}, "confirmed"), ({}, "refuted"), ({0: "2"}, None)])
def test_outcome_set_by_the_rule_and_no_mastery_change(q1, wrong, expected):
    before = mastery_snapshot(q1)
    import_events(q1, divisions("q1", (53, 7), wrong, 1, start=5))
    mastery_after_probe = mastery_snapshot(q1)
    write_hypothesis(q1, "q1", "h:q1:1", "sub_regroup", wrong_entries(q1, "q1")[:3], "q1-a5", "2026-11-02T10:00:00.000Z",
                     "t", "test")
    assert rows(q1, "MATCH (h:Hypothesis) RETURN h.outcome AS o") == [{"o": "open"}]
    out = resolve_hypothesis(q1, "h:q1:1")
    assert mastery_snapshot(q1) == mastery_after_probe and before != mastery_after_probe
    cfg = load_config()
    assert out["outcome"] == outcome_rule(out["opportunities"], out["right"], out["matching_errors"] > 0,
                                          cfg["struggling_max_accuracy"])
    if expected:
        assert out["outcome"] == expected
    (audit,) = run_query(q1, "hypothesis_audit")
    assert audit["outcome"] == out["outcome"] and audit["probe_attempt"] == "q1-a5"
    assert sorted(e["entry"] for e in audit["rests_on"]) == wrong_entries(q1, "q1")[:3]
    assert {e["error"] for e in audit["rests_on"]} == {"E_SUB_REGROUP"}


def test_loop_on_a_dev_student_records_every_probe_and_changes_no_status():
    """The same simulated student with the graph policy and with the hypothesis loop (same choices): every status
    is identical, so the hypotheses changed none."""
    from stepwise.agent.policies import GraphRulesPolicy
    from stepwise.graph.store import open_store
    truth = next(t for t in load_truths("dev") if t.alias == "dev-18")
    out = {}
    for pol in (GraphRulesPolicy(), HypothesisRulesPolicy()):
        with open_store(":memory:") as c:
            r = run_session(c, truth, pol, budget=8)
            st = rows(c, "MATCH (:Student)-[:HAS]->(m:Mastery)-[:OF]->(k:Skill) WHERE NOT (m)<-[:SUPERSEDES]-() "
                         "RETURN k.id AS k, m.status AS s, m.opportunities AS n ORDER BY k")
            audit = run_query(c, "hypothesis_audit")
        out[pol.name] = (st, [s.problem for s in r.steps], r, audit)
    assert out["graph-rules"][0] == out["hypothesis-rules"][0]
    assert out["graph-rules"][1] == out["hypothesis-rules"][1]
    r, audit = out["hypothesis-rules"][2], out["hypothesis-rules"][3]
    assert len(r.hypotheses) == len(audit) >= 3
    for h in audit:
        assert h["rests_on"] and h["probe_attempt"] and h["outcome"] in {"confirmed", "refuted", "inconclusive"}
    assert "sub_regroup" in {h["skill"] for h in audit if h["outcome"] == "confirmed"}


def test_behaviour_summary_uses_behavioural_words_only(mem):
    load_vocabulary(mem)
    import_events(mem, participant(1, planted=True, seed=0))
    view = HypothesisView(mem, "syn01")
    skills = [r["k"] for r in rows(mem, "MATCH (:Step)-[:EXERCISES]->(k:Skill) RETURN DISTINCT k.id AS k ORDER BY k")]
    seen = 0
    for k in skills + ["frac_simplify"]:
        s = view.get_behaviour_summary(k)
        assert wording_ok(s), s["summary"]
        assert not set(_words(s["summary"])) & TRAIT_WORDS
        seen += s["entries"] > 0
    assert seen >= 3
    assert not wording_ok({"skill": "x", "summary": "3 first entries; the student seems careless."})
    assert not wording_ok({"skill": "x", "summary": "Median pause 2.0 s, anxious."})


def test_behaviour_summary_leaves_out_time_away(mem):
    load_vocabulary(mem)
    import_events(mem, participant(2, planted=False, seed=0))
    s = behaviour_summary(mem, "syn02", "mult_facts_high")
    all_first = rows(mem, "MATCH (:Step)-[:EXERCISES]->(:Skill {id: 'mult_facts_high'}) WITH 1 AS one "
                          "MATCH (s:Step)-[:EXERCISES]->(:Skill {id: 'mult_facts_high'}) "
                          "MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true}) WHERE e.latency_first_key_ms IS NOT NULL "
                          "AND coalesce(e.away_ms, 0) = 0 AND NOT e.idle_flag RETURN count(DISTINCT e) AS n")
    assert s["entries"] == all_first[0]["n"] > 0


def test_probe_basis_survives_recording_and_replay(tmp_path):
    rec = Recorder(tmp_path / "r.jsonl", "test")
    d = Decision("subtraction", {}, "sub_regroup", "why", "llm-hypothesis", basis=["a:e1", "a:e2"])
    rec.write(2, 0, "x", d, None)
    rec.write(3, 0, "y", Decision("subtraction", {}, None, "plain", "llm-hypothesis"), None)
    replay = RecordedAgent(tmp_path / "r.jsonl", "hypothesis", "rec")
    view = type("V", (), {"observation": lambda self: {}})()
    assert replay.decide(view).basis == ["a:e1", "a:e2"]
    assert replay.decide(view).basis is None


def test_rule_policy_rationales_use_no_trait_words():
    """validate_probe rejects trait words in a stored rationale; the deterministic policies write rationales too,
    so their wording must pass (a "clearly weak" once made the loop's probes fall back)."""
    import inspect
    import re
    from stepwise.agent import policies
    words = {w for s in re.findall(r'"([^"]*)"', inspect.getsource(policies)) for w in _words(s)}
    assert not words & TRAIT_WORDS
