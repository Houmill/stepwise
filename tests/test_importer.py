"""Importer: judging entries, replacements, idempotence, timeline."""

from stepwise.graph.importer import import_events, read_events, import_session_file
from stepwise.graph.store import counts, open_store, run_query
from stepwise.procedures import get

from conftest import ROOT, ev_end, ev_entry, ev_start, solve_events
from helpers import dump

SESSION = ROOT / "data" / "synth" / "dev" / "dev-11.jsonl"


def test_same_session_twice_gives_identical_graph(tmp_path):
    path = str(tmp_path / "s.rl")
    with open_store(path) as c:
        import_session_file(c, SESSION)
        first = dump(c)
        import_session_file(c, SESSION)
        second = dump(c)
    assert first == second
    assert len(first[0]) > 100 and len(first[1]) > 100


def test_replaced_entry_keeps_history(mem):
    # 756 / 4: first subtraction written 2, replaced by 3 before moving on
    aid = "rep-a1"
    t = lambda s: f"2026-11-02T09:00:{s:02d}.000Z"
    evs = [ev_start(aid, "rep", "long_division", (756, 4), t(0)),
           ev_entry(aid, 0, 0, "estimate", "1", t(1)), ev_entry(aid, 1, 1, "multiply", "4", t(2)),
           ev_entry(aid, 2, 2, "subtract", "2", t(3)), ev_entry(aid, 3, 2, "subtract", "3", t(4), replaces=f"{aid}:e2")]
    vals = ["5", "8", "32", "3", "6", "9", "36", "0", "0"]
    for i, v in enumerate(vals):
        evs.append(ev_entry(aid, 4 + i, 3 + i, get("long_division").expected_steps(
            get("long_division").problem((756, 4)))[3 + i].kind, v, t(5 + i)))
    evs.append(ev_end(aid, t(30)))
    (ja,) = import_events(mem, evs)
    assert ja.final_correct
    replay = run_query(mem, "attempt_replay", {"attempt": aid})
    step2 = [r for r in replay if r["step"] == 2][0]
    assert [e["value"] for e in step2["entries"]] == ["2", "3"]
    assert step2["entries"][1]["replaces"] == f"{aid}:e2"
    first = [e for e in step2["entries"] if e["is_first"]]
    assert len(first) == 1 and first[0]["value"] == "2" and first[0]["correct_given_prior"] is False


def test_idle_time_is_flagged(mem):
    proc = get("subtraction")
    evs = solve_events(proc, proc.problem((87, 23)), "idle-a1", "idle")
    evs[1]["ms_since_prev"] = 10_000_000
    (ja,) = import_events(mem, evs)
    assert ja.entries[0].idle_flag and not any(e.idle_flag for e in ja.entries[1:])


def test_timeline_links_attempts_in_order(mem):
    proc = get("subtraction")
    evs = []
    for i, ops in enumerate([(87, 23), (52, 17), (61, 8)]):
        evs += solve_events(proc, proc.problem(ops), f"tl-a{i}", "tl", minute=10 - i)
    import_events(mem, evs)
    chain = [r["x"] for r in mem.execute("MATCH (a:Attempt)-[:NEXT]->(b:Attempt) RETURN a.id AS x ORDER BY a.started_at")]
    assert chain == ["tl-a2", "tl-a1"]
    assert counts(mem)["[:NEXT]"] == 2
