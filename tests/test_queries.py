"""Named queries on fixture graphs with known answers; all queries are read-only."""

import re

import pytest

from stepwise.graph.importer import import_events
from stepwise.graph.store import load_query, run_query
from stepwise.procedures import get

from conftest import ROOT, solve_events

WRITE = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD)\b", re.I)


def divisions(alias, ops, wrong, n, day=2):
    proc = get("long_division")
    out = []
    for i in range(n):
        out += solve_events(proc, proc.problem(ops), f"{alias}-a{i}", alias, day=day, minute=i, wrong=wrong)
    return out


@pytest.fixture
def two_students(mem):
    import_events(mem, divisions("q1", (53, 7), {2: "16"}, 6))   # wrong regroup subtraction
    import_events(mem, divisions("q2", (97, 4), {}, 7))          # all right
    return mem


def test_no_query_writes():
    files = sorted((ROOT / "queries").glob("*.cypher"))
    assert len(files) >= 8
    for f in files:
        assert not WRITE.search(load_query(f.stem)), f.name


def test_root_cause_path_and_evidence(two_students):
    rows = run_query(two_students, "root_cause", {"alias": "q1"})
    r = [x for x in rows if x["struggling"] == "long_division" and x["cause"] == "sub_regroup"][0]
    assert r["path"][:2] == ["long_division", "sub_regroup"] and r["cause_depth"] == 1
    assert r["accuracy"] == 0.0 and r["opportunities"] == 6
    assert len(r["evidence"]) == 6
    assert {e["error"] for e in r["evidence"]} == {"E_SUB_REGROUP"}
    assert {e["value"] for e in r["evidence"]} == {"16"} and {e["expected"] for e in r["evidence"]} == {"4"}
    assert run_query(two_students, "root_cause", {"alias": "q2"}) == []


def test_error_patterns(two_students):
    rows = run_query(two_students, "error_patterns", {"alias": "q1", "min_attempts": 3})
    assert [(r["error_type"], r["attempts"]) for r in rows] == [("E_SUB_REGROUP", 6)]
    assert rows[0]["points_to"] == ["sub_regroup"]
    assert run_query(two_students, "error_patterns", {"alias": "q2", "min_attempts": 1}) == []


def test_skill_timeline_and_summary(two_students):
    tl = run_query(two_students, "skill_timeline", {"alias": "q1", "skill": "sub_regroup"})
    # one version per change of evidence (r5); the statuses run unknown, then struggling
    statuses = [r["status"] for r in tl]
    assert [s for i, s in enumerate(statuses) if i == 0 or s != statuses[i - 1]] == ["unknown", "struggling"]
    assert tl[0]["supersedes"] is None
    assert all(tl[i]["supersedes"] == tl[i - 1]["mastery"] for i in range(1, len(tl)))
    assert [r["current"] for r in tl] == [False] * (len(tl) - 1) + [True]
    assert tl[-1]["evidence"] == 6
    ms = {r["skill"]: r for r in run_query(two_students, "mastery_summary", {"alias": "q2"})}
    assert ms["mult_facts_low"]["status"] == "mastered"
    assert ms["zero_in_quotient"]["status"] == "unknown" and ms["zero_in_quotient"]["opportunities"] == 0


def test_skill_timeline_orders_versions_by_number_not_text(mem):
    """Versions can share an as_of (attempts imported out of order), and 'm:t:k:10' < 'm:t:k:9' as text."""
    from stepwise.report.teacher import status_runs
    mem.execute("MERGE (:Skill {id: 'sub_regroup'})")
    mem.execute("CREATE (:Student {alias: 't'})")
    statuses = ["unknown"] * 2 + ["struggling"] * 7 + ["developing"] * 3  # versions 1..12
    for i, st in enumerate(statuses, 1):
        mem.execute(
            "MATCH (s:Student {alias: 't'}), (k:Skill {id: 'sub_regroup'}) "
            "CREATE (s)-[:HAS]->(m:Mastery {id: $id, seq: $seq, status: $st, as_of: '2026-11-05T10:00:00Z', "
            "current: $cur, evidence_count: $seq})-[:OF]->(k)",
            {"id": f"m:t:sub_regroup:{i}", "seq": i, "st": st, "cur": i == len(statuses)})
        if i > 1:
            mem.execute("MATCH (m:Mastery {id: $a}), (o:Mastery {id: $b}) CREATE (m)-[:SUPERSEDES]->(o)",
                        {"a": f"m:t:sub_regroup:{i}", "b": f"m:t:sub_regroup:{i - 1}"})
    want = list(range(1, len(statuses) + 1))
    tl = run_query(mem, "skill_timeline", {"alias": "t", "skill": "sub_regroup"})
    assert [r["seq"] for r in tl] == want
    assert all(tl[i]["supersedes"] == tl[i - 1]["mastery"] for i in range(1, len(tl)))
    assert [r["status"] for r in status_runs(tl)] == ["unknown", "struggling", "developing"]
    assert status_runs(tl)[-1]["text"].endswith("latest on 12 entries")
    mem.execute("MATCH (m:Mastery) REMOVE m.seq")  # a store written before seq: the id's number orders it
    assert [r["seq"] for r in run_query(mem, "skill_timeline", {"alias": "t", "skill": "sub_regroup"})] == want


def test_class_queries(two_students):
    blockers = run_query(two_students, "class_blockers")
    assert blockers[0]["skill"] == "sub_regroup" and blockers[0]["students"] == ["q1"]
    helpers = run_query(two_students, "who_needs_help")
    assert helpers[0]["alias"] == "q1"


def test_recent_attempts_has_no_step_data(two_students):
    rows = run_query(two_students, "recent_attempts", {"alias": "q1", "limit": 3})
    assert len(rows) == 3 and set(rows[0]) == {"at", "procedure", "operands", "final_correct"}
    assert not any(r["final_correct"] for r in rows)


def test_root_cause_recent_only_matches_the_config_and_the_diagnosis(store_copy):
    """The r6 check runs in Python (diagnosis.gate) and, for anyone exploring with the CLI or MCP, as the
    query's `recent_only` column; both must say the same, with the thresholds from rules/config.json."""
    from stepwise.diagnosis import diagnose
    from stepwise.graph.store import open_store
    from stepwise.rules.mastery import load_config
    cfg = load_config()
    q = load_query("root_cause")
    assert f">= {cfg['min_opportunities']} AND" in q
    assert f"alltime_accuracy <= {cfg['cause_max_alltime_accuracy']:.2f}" in q
    held = 0
    with open_store(store_copy("class.rl"), read_only=True) as c:
        aliases = [r["a"] for r in c.execute("MATCH (s:Student) RETURN s.alias AS a ORDER BY a")]
        assert len(aliases) == 30
        for a in aliases:
            flagged = {r["cause"]: r["recent_only"] for r in run_query(c, "root_cause", {"alias": a}) if r["cause"]}
            d = diagnose(c, a)
            assert {x.skill for x in d.causes} == {k for k, v in flagged.items() if not v}, a
            assert {x.skill for x in d.recent_only} == {k for k, v in flagged.items() if v}, a
            held += len(d.recent_only)
    assert held > 0  # the check is exercised (dev-17 place_value, dev-28 and dev-02 sub_regroup, ...)


def test_committed_stores_have_the_query_indexes(store_copy):
    from stepwise.graph.schema import INDEXES
    from stepwise.graph.store import open_store
    for name in ("student_single_gap.rl", "student_thin_data.rl", "class.rl"):
        with open_store(store_copy(name), read_only=True) as c:
            have = {(tuple(r["labelsOrTypes"] or ()), tuple(r["properties"] or ())) for r in c.execute("SHOW INDEXES")}
        for _, label, prop in INDEXES:
            assert ((label,), (prop,)) in have, (name, label, prop)
