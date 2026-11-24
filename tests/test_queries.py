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


def test_class_queries(two_students):
    blockers = run_query(two_students, "class_blockers")
    assert blockers[0]["skill"] == "sub_regroup" and blockers[0]["students"] == ["q1"]
    helpers = run_query(two_students, "who_needs_help")
    assert helpers[0]["alias"] == "q1"


def test_recent_attempts_has_no_step_data(two_students):
    rows = run_query(two_students, "recent_attempts", {"alias": "q1", "limit": 3})
    assert len(rows) == 3 and set(rows[0]) == {"at", "procedure", "operands", "final_correct"}
    assert not any(r["final_correct"] for r in rows)
