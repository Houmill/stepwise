"""Mastery rules: each status, boundaries, idempotence, history."""

import pytest

from stepwise.diagnosis import diagnose
from stepwise.graph.importer import import_events
from stepwise.rules.mastery import Opportunity, judge, load_config, recompute_mastery
from stepwise.procedures import get

from conftest import solve_events

CFG = load_config()
AS_OF = "2026-11-20T00:00:00Z"


def opps(pattern, errors=None, day=10):
    """pattern: string of 1/0 (oldest first)."""
    errors = errors or {}
    return [Opportunity(f"2026-11-{day:02d}T09:{i:02d}:00Z", c == "1", tuple(errors.get(i, ())), (f"e{i}",))
            for i, c in enumerate(pattern)]


@pytest.mark.parametrize("pattern,status", [
    ("11111", "unknown"),         # 5 < min 6
    ("111111", "mastered"),       # exactly 6
    ("000000", "struggling"),
    ("111110110111", "developing"),  # 10/12 = 0.833
])
def test_each_status_and_minimum(pattern, status):
    assert judge("k", opps(pattern), AS_OF, CFG).status == status


def test_boundaries():
    # 0.85 is mastered; just below is developing
    assert judge("k", opps("1" * 17 + "000"), AS_OF, {**CFG, "window": 20}).status == "mastered"
    assert judge("k", opps("1" * 10 + "00"), AS_OF, CFG).status == "developing"     # 0.833
    # 0.60 is struggling; just above is developing
    assert judge("k", opps("1" * 6 + "0" * 4), AS_OF, CFG).status == "struggling"   # 0.60
    assert judge("k", opps("1" * 7 + "0" * 4), AS_OF, CFG).status == "developing"   # 0.636


def test_window_keeps_only_recent():
    j = judge("k", opps("0" * 20 + "1" * 12), AS_OF, CFG)
    assert j.opportunities == 12 and j.status == "mastered" and len(j.evidence) == 12
    assert (j.alltime_opportunities, j.alltime_accuracy) == (32, 0.375)  # every opportunity, for the r6 gate


def test_repeated_error_makes_struggling():
    n = CFG["repeat_error_count"]  # accuracy (12 - n)/12 stays above the struggling bound
    assert (12 - n) / 12 > CFG["struggling_max_accuracy"]
    wrong = list(range(12 - n, 12))
    errs = {i: ("E_SUB_REGROUP",) for i in wrong}
    j = judge("k", opps("1" * (12 - n) + "0" * n, errs), AS_OF, CFG)
    assert j.status == "struggling" and j.repeated_error == "E_SUB_REGROUP"
    # one repeat fewer is not enough
    fewer = {i: ("E_SUB_REGROUP",) for i in wrong[1:]}
    fewer[wrong[0]] = ("E_SUB_BASIC",)
    assert judge("k", opps("1" * (12 - n) + "0" * n, fewer), AS_OF, CFG).status == "developing"
    # E_UNCLASSIFIED never counts as a repeated error
    unc = {i: ("E_UNCLASSIFIED",) for i in wrong}
    assert judge("k", opps("1" * (12 - n) + "0" * n, unc), AS_OF, CFG).status == "developing"


def test_stale_evidence_is_unknown():
    assert judge("k", opps("111111", day=1), "2026-12-30T00:00:00Z", CFG).status == "unknown"
    assert judge("k", opps("111111", day=1), "2026-11-25T00:00:00Z", CFG).status == "mastered"


def _wrong_regroup_divisions(n, day=2):
    proc = get("long_division")
    p = proc.problem((53, 7))
    evs = []
    for i in range(n):
        evs += solve_events(proc, p, f"r-a{i}", "r", day=day, minute=i, wrong={2: "16"})
    return evs


def test_history_and_idempotent_recompute(mem):
    import_events(mem, _wrong_regroup_divisions(6))
    before = mem.execute("MATCH (m:Mastery) RETURN count(m) AS n").single()["n"]
    assert recompute_mastery(mem, "r", "2026-11-02T10:00:00Z") == []  # same evidence: nothing new
    assert mem.execute("MATCH (m:Mastery) RETURN count(m) AS n").single()["n"] == before
    cur = mem.execute("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'sub_regroup'}) "
                      "RETURN m.status AS s, m.rules_version AS rv").single()
    assert cur["s"] == "struggling" and cur["rv"] == CFG["rules_version"]
    based = mem.execute("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'sub_regroup'}) "
                        "MATCH (m)-[:BASED_ON]->(e:Entry) RETURN count(e) AS n").single()["n"]
    assert based == 6


def test_judgement_is_renewed_when_newer_practice_arrives(mem):
    """Same status, newer evidence: a new version cites the newest practice and supersedes the old one."""
    import_events(mem, _wrong_regroup_divisions(6))
    first = mem.execute("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'sub_regroup'}) "
                        "RETURN m.id AS id, m.status AS s").single()
    proc = get("long_division")
    newer = solve_events(proc, proc.problem((53, 7)), "r-new", "r", day=4, minute=0, wrong={2: "16"})
    import_events(mem, newer)
    cur = mem.execute(
        "MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'sub_regroup'}) "
        "OPTIONAL MATCH (m)-[:SUPERSEDES]->(old:Mastery) "
        "RETURN m.id AS id, m.status AS s, old.id AS old, "
        "[(m)-[:BASED_ON]->(e:Entry) | e.id] AS ev").single()
    assert cur["s"] == first["s"] == "struggling"
    assert cur["id"] != first["id"] and cur["old"] == first["id"]
    assert any(e.startswith("r-new") for e in cur["ev"])
    assert mem.execute("MATCH (m:Mastery {id: $id}) RETURN m.current AS c", {"id": first["id"]}).single()["c"] is False
    d = diagnose(mem, "r")
    assert any(e["entry"].startswith("r-new") for e in d.causes[0].evidence)


def test_judgement_is_renewed_when_its_numbers_change_on_the_same_evidence(mem):
    """Same status and evidence entries, different accuracy: e.g. an attempt downloaded mid-problem and
    imported again once finished (its final answer now right). The current node must state the new numbers."""
    import_events(mem, _wrong_regroup_divisions(6))
    q = ("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'long_division'}) "
         "RETURN m.id AS id, m.seq AS seq, m.status AS s, m.first_entry_accuracy AS acc, "
         "[(m)-[:BASED_ON]->(e:Entry) | e.id] AS ev")
    first = mem.execute(q).single()
    assert first["s"] == "struggling" and first["acc"] == 0.0
    mem.execute("MATCH (a:Attempt {id: 'r-a5'}) SET a.final_correct = true")
    changed = recompute_mastery(mem, "r", "2026-11-02T10:00:00Z")
    assert [j.skill for j in changed] == ["long_division"]
    cur = mem.execute(q).single()
    assert cur["s"] == "struggling" and set(cur["ev"]) == set(first["ev"])  # same status, same entries
    assert cur["acc"] == round(1 / 6, 4) and cur["seq"] == first["seq"] + 1 and cur["id"] != first["id"]
    assert recompute_mastery(mem, "r", "2026-11-02T10:00:00Z") == []  # and then it is idempotent again


def test_unchanged_compares_every_stated_number():
    from stepwise.rules.mastery import Judgement, unchanged
    j = Judgement("k", "struggling", 6, 0.5, ["e1", "e2"], "E_SUB_REGROUP")
    cur = {"status": "struggling", "opportunities": 6, "accuracy": 0.5, "repeated_error": "E_SUB_REGROUP",
           "evidence": ["e2", "e1"], "alltime_opportunities": 0, "alltime_accuracy": None}
    assert unchanged(cur, j) and not unchanged(None, j)
    for key, value in (("status", "developing"), ("opportunities", 7), ("accuracy", 0.6),
                       ("repeated_error", None), ("evidence", ["e1"]), ("alltime_opportunities", 9),
                       ("alltime_accuracy", 0.4)):
        assert not unchanged({**cur, key: value}, j), key


def test_cross_procedure_evidence_changes_the_division_root_cause(mem):
    import_events(mem, _wrong_regroup_divisions(6))
    d = diagnose(mem, "r")
    assert "long_division" in d.struggling and d.top == ["sub_regroup"]
    assert d.causes[0].path == ["long_division", "sub_regroup"]
    # now the student practises subtraction with regrouping, all right
    proc = get("subtraction")
    evs = []
    for i in range(4):
        evs += solve_events(proc, proc.problem((503, 178)), f"r-s{i}", "r", day=3, minute=i)
    import_events(mem, evs)
    chain = [r["s"] for r in mem.execute(
        "MATCH (:Student {alias: 'r'})-[:HAS]->(m:Mastery)-[:OF]->(:Skill {id: 'sub_regroup'}) "
        "RETURN m.status AS s ORDER BY m.seq")]
    assert chain[0] == "unknown" and "struggling" in chain and chain[-1] == "mastered"
    sup = mem.execute("MATCH (n:Mastery)-[:SUPERSEDES]->(o:Mastery)-[:OF]->(:Skill {id: 'sub_regroup'}) "
                      "RETURN count(*) AS n, collect(o.current) AS cur").single()
    assert sup["n"] == len(chain) - 1 and not any(sup["cur"])
    d2 = diagnose(mem, "r")
    assert "long_division" in d2.struggling and "sub_regroup" not in d2.top


def test_gate_names_a_cause_only_when_all_time_accuracy_agrees(mem, monkeypatch):
    import stepwise.diagnosis as dg
    proc = get("long_division")
    right = []
    for i in range(20):  # a long run of right regrouping, then a cluster of errors
        right += solve_events(proc, proc.problem((53, 7)), f"r-g{i}", "r", day=1, minute=i)
    import_events(mem, right + _wrong_regroup_divisions(6))
    cur = mem.execute("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'sub_regroup'}) "
                      "RETURN m.status AS s, m.alltime_opportunities AS n, m.alltime_accuracy AS acc").single()
    assert cur["s"] == "struggling" and cur["n"] == 26 and cur["acc"] > CFG["struggling_max_accuracy"]
    monkeypatch.setattr(dg, "load_config", lambda: {**CFG, "cause_max_alltime_accuracy": 0.6})
    d = diagnose(mem, "r")
    assert d.top == [] and [c.skill for c in d.recent_only] == ["sub_regroup"]
    assert "Struggling recently, not overall (watch): sub_regroup" in dg.format_diagnosis(d)
    monkeypatch.setattr(dg, "load_config", lambda: {**CFG, "cause_max_alltime_accuracy": None})
    assert diagnose(mem, "r").top == ["sub_regroup"]  # gate off: named, as in r5


def test_gate_names_a_steady_gap(mem, monkeypatch):
    import stepwise.diagnosis as dg
    monkeypatch.setattr(dg, "load_config", lambda: {**CFG, "cause_max_alltime_accuracy": 0.6})
    import_events(mem, _wrong_regroup_divisions(6))
    d = diagnose(mem, "r")
    assert d.top == ["sub_regroup"] and d.recent_only == []


def test_window_spans_the_last_attempts_not_one_lucky_problem():
    """Five opportunities per problem: one fully right problem must not outvote three weak ones."""
    k = CFG["min_window_attempts"]
    assert CFG["window"] < 5 * k  # otherwise the widening never applies here
    o = []
    for a, pattern in enumerate(["10000", "01000", "00100", "10000", "11111"]):  # oldest first
        for i, c in enumerate(pattern):
            o.append(Opportunity(f"2026-11-10T09:{a * 5 + i:02d}:00Z", c == "1", () if c == "1" else ("E_SUB_REGROUP",),
                                 (f"a{a}:e{i}",), f"a{a}"))
    j = judge("sub_regroup", o, AS_OF, CFG)
    assert j.opportunities == 5 * k  # the last k attempts, not just the last 12 opportunities
    assert j.status == "struggling" and j.accuracy == round(8 / 20, 4)
    # Without attempt ids every opportunity is its own attempt: the plain window of 12.
    plain = [Opportunity(x.at, x.ok, x.errors, x.evidence) for x in o]
    assert judge("sub_regroup", plain, AS_OF, CFG).opportunities == CFG["window"]
