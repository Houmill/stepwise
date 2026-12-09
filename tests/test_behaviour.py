"""Behaviour capture, event format 2 (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md sections 3 and 10).

Hand-built event sequences with known answers for every derived measure, the tab-away exclusion, format 1
compatibility, and that behaviour never reaches a mastery status or the teacher store."""

import copy
import json

import pytest
from conftest import solve_events

from stepwise.graph import behaviour as bh
from stepwise.graph.importer import ImportError_, import_events
from stepwise.graph.store import open_store, rows
from stepwise.procedures import get
from stepwise.report.summary import export_summary, import_summary


def key(step, t, value=None):
    return {"type": "key", "step_index": step, "t": t, "kind": "delete" if value is None else "digit",
            **({} if value is None else {"value": value})}


def focus(step, t):
    return {"type": "focus", "step_index": step, "t": t}


def entry(eid, step, value, t):
    return {"entry_id": eid, "step_index": step, "value": value, "t": t}


def test_latency_typing_and_no_edits():
    m = bh.entry_measures([entry("e0", 0, "35", 2600)],
                          [focus(0, 1000), key(0, 2200, "3"), key(0, 2400, "5")])["e0"]
    assert m == {"t": 2600, "latency_first_key_ms": 1200, "typing_ms": 400, "edits_before_commit": 0,
                 "changed_before_commit": False, "away_ms": 0, "after_feedback": "none"}


def test_edit_that_changes_the_value_and_one_that_does_not():
    changed = bh.entry_measures([entry("e0", 0, "3", 900)],
                                [focus(0, 0), key(0, 100, "2"), key(0, 300), key(0, 500, "3")])["e0"]
    assert (changed["edits_before_commit"], changed["changed_before_commit"]) == (1, True)
    same = bh.entry_measures([entry("e0", 0, "35", 900)],
                             [focus(0, 0), key(0, 100, "3"), key(0, 200, "5"), key(0, 300), key(0, 400, "5")])["e0"]
    assert (same["edits_before_commit"], same["changed_before_commit"]) == (1, False)


def test_deletes_clearing_an_earlier_commit_are_not_edits_and_episodes_are_per_commit():
    evs = [focus(0, 0), key(0, 100, "2"), focus(0, 5000), key(0, 5600), key(0, 5800, "3")]
    m = bh.entry_measures([entry("e0", 0, "2", 400), entry("e1", 0, "3", 6000)], evs)
    assert m["e0"]["typing_ms"] == 300 and m["e0"]["latency_first_key_ms"] == 100
    assert m["e1"]["latency_first_key_ms"] == 600       # from the second focus, not the first
    assert m["e1"]["edits_before_commit"] == 0           # the delete only cleared the committed "2"
    assert m["e1"]["changed_before_commit"] is False


def test_tab_away_time_is_excluded_from_both_latencies_and_reported():
    vis = [{"type": "visibility", "state": "hidden", "t": 1500}, {"type": "visibility", "state": "visible", "t": 9500},
           {"type": "visibility", "state": "hidden", "t": 10_100}, {"type": "visibility", "state": "visible", "t": 10_300}]
    m = bh.entry_measures([entry("e0", 0, "35", 10_500)], [focus(0, 1000), key(0, 10_000, "3"), key(0, 10_200, "5")],
                          vis)["e0"]
    assert m["latency_first_key_ms"] == 9000 - 8000      # 1000 -> 10000, of which 8000 hidden
    assert m["typing_ms"] == 500 - 200                    # 10000 -> 10500, of which 200 hidden
    assert m["away_ms"] == 8200


def test_after_feedback_is_the_latest_feedback_of_the_attempt_before_the_entry():
    fb = [{"type": "feedback_shown", "step_index": 0, "correct": False, "t": 1000},
          {"type": "feedback_shown", "step_index": 1, "correct": True, "t": 3000}]
    m = bh.entry_measures([entry("e0", 0, "1", 900), entry("e1", 1, "2", 2000), entry("e2", 2, "3", 4000)], fb)
    assert [m[e]["after_feedback"] for e in ("e0", "e1", "e2")] == ["none", "wrong", "right"]
    assert m["e1"]["latency_first_key_ms"] is None        # no key events: nothing to measure


def test_z_latency_within_person_and_step_kind():
    rs = [{"id": f"m{i}", "kind": "multiply", "latency": x, "away": 0, "idle": False} for i, x in enumerate([1000, 2000, 3000])]
    rs += [{"id": "s0", "kind": "subtract", "latency": 9000, "away": 0, "idle": False},
           {"id": "m9", "kind": "multiply", "latency": 50_000, "away": 4000, "idle": False}]
    z = bh.z_scores(rs)
    assert (z["m0"], z["m1"], z["m2"]) == (-1.0, 0.0, 1.0)
    assert z["s0"] is None and z["m9"] is None            # too few of its kind; tab away


def test_compact_log():
    log = bh.compact_log([focus(0, 5), key(0, 10, "7"), key(0, 20),
                          {"type": "feedback_shown", "step_index": None, "correct": True, "t": 30}],
                         [{"type": "visibility", "state": "hidden", "t": 12}, {"type": "visibility", "state": "hidden", "t": 99}],
                         (5, 30))
    assert json.loads(log) == [[5, "f", 0, None], [10, "k", 0, "7"], [12, "h", None, None], [20, "d", 0, None], [30, "F", -1, 1]]


# ---- import ---------------------------------------------------------------------------------------------

def v2_session(alias="p01", n=4, slow_step=None):
    """Format 2 session: subtraction problems solved right, each box focused, typed and committed."""
    proc = get("subtraction")
    out = [{"type": "session_start", "format": 2, "session_id": "s1", "student": alias, "at": "2026-11-02T09:00:00.000Z",
            "t": 0, "input": "keyboard", "viewport": "1180x860", "feedback": "end"}]
    t = 0
    for k in range(n):
        problem = proc.problem([700 + 10 * k + 2, 158])
        evs = solve_events(proc, problem, f"{alias}-a{k}", alias, minute=k)
        for ev in evs:
            if ev["type"] == "entry":
                t += 300
                out.append({"type": "focus", "attempt_id": ev["attempt_id"], "step_index": ev["step_index"], "t": t})
                t += 2000 if ev["step_index"] == slow_step else 700
                for c in ev["value"]:
                    out.append({"type": "key", "attempt_id": ev["attempt_id"], "step_index": ev["step_index"],
                                "kind": "digit", "value": c, "t": t})
                    t += 150
                ev["t"] = t
            elif ev["type"] == "attempt_end":
                ev["t"] = t + 100
            out.append(ev)
    return out


def strip_v2(events):
    old = [copy.deepcopy(e) for e in events if e["type"] not in bh.ATTEMPT_EVENTS + bh.SESSION_EVENTS]
    for e in old:
        e.pop("t", None)
    return old


NEW_ENTRY_KEYS = {"t", "latency_first_key_ms", "typing_ms", "edits_before_commit", "changed_before_commit",
                  "away_ms", "after_feedback", "z_latency"}
NEW_ATTEMPT_KEYS = {"session_id", "input", "viewport", "block", "study_index", "behaviour_log"}


def props(conn, label):
    return {k for r in rows(conn, f"MATCH (n:{label}) RETURN keys(n) AS k") for k in r["k"]}


def test_format_1_session_gets_no_behaviour_properties():
    with open_store(":memory:") as c:
        import_events(c, strip_v2(v2_session()))
        assert not props(c, "Entry") & NEW_ENTRY_KEYS
        assert not props(c, "Attempt") & NEW_ATTEMPT_KEYS


def test_format_2_session_stores_measures_and_the_log():
    with open_store(":memory:") as c:
        import_events(c, v2_session(slow_step=0))
        e = rows(c, "MATCH (a:Attempt {id: 'p01-a0'})-[:HAS_STEP]->(s:Step {index: 0})-[:HAS_ENTRY]->(e:Entry) "
                    "RETURN e.latency_first_key_ms AS lat, e.typing_ms AS typ, e.edits_before_commit AS ed, "
                    "e.changed_before_commit AS ch, e.away_ms AS away, e.after_feedback AS fb, e.z_latency AS z, "
                    "a.input AS input, a.session_id AS sid, a.behaviour_log AS log")[0]
        assert (e["lat"], e["ed"], e["ch"], e["away"], e["fb"], e["input"], e["sid"]) == \
            (2000, 0, False, 0, "none", "keyboard", "s1")
        assert e["z"] is not None and e["z"] > 0        # slower than this person's other entries of that kind
        assert json.loads(e["log"])[0][1] == "f"


def test_behaviour_changes_no_mastery_status_and_no_diagnosis():
    def statuses(events):
        with open_store(":memory:") as c:
            import_events(c, events)
            return rows(c, "MATCH (m:Mastery)-[:OF]->(k:Skill) RETURN k.id AS k, m.seq AS seq, m.status AS s, "
                           "m.first_entry_accuracy AS acc, m.current AS cur ORDER BY k, seq")
    ev = v2_session(n=8, slow_step=1)
    assert statuses(ev) == statuses(strip_v2(ev))


def test_teacher_store_gets_no_behaviour():
    with open_store(":memory:") as c:
        import_events(c, v2_session(n=8))
        summary = export_summary(c, "p01")
    assert not NEW_ENTRY_KEYS & {k for e in summary.get("entries", []) for k in e}
    with open_store(":memory:") as t:
        import_summary(t, summary)
        assert not props(t, "Entry") & NEW_ENTRY_KEYS


def test_a_newer_format_is_refused_and_orphan_behaviour_is_an_error():
    ev = v2_session()
    ev[0] = {**ev[0], "format": 3}
    with open_store(":memory:") as c, pytest.raises(ImportError_, match="format 3"):
        import_events(c, ev)
    with open_store(":memory:") as c, pytest.raises(ImportError_, match="unknown attempt"):
        import_events(c, [{"type": "focus", "attempt_id": "nope", "step_index": 0, "t": 1}])
