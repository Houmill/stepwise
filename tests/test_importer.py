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


def _short_division(aid, sub_value="3"):
    # 756 / 4, the first three steps only; the subtraction 7 - 4 written as `sub_value`
    t = lambda s: f"2026-11-02T09:00:{s:02d}.000Z"
    return [ev_start(aid, "orph", "long_division", (756, 4), t(0)),
            ev_entry(aid, 0, 0, "estimate", "1", t(1)), ev_entry(aid, 1, 1, "multiply", "4", t(2)),
            ev_entry(aid, 2, 2, "subtract", sub_value, t(3)), ev_end(aid, t(4))]


def test_entry_without_attempt_start_is_an_error_unless_skipping(mem):
    orphan = ev_entry("gone-a1", 0, 2, "subtract", "3", "2026-11-02T08:59:00.000Z")
    events = [orphan] + _short_division("kept-a1")
    import pytest
    from stepwise.graph.importer import ImportError_
    with pytest.raises(ImportError_, match="unknown attempt gone-a1"):
        import_events(mem, events)
    skipped = []
    (ja,) = import_events(mem, events, skipped=skipped)
    assert ja.id == "kept-a1" and skipped == [orphan]


def test_import_session_cli_warns_about_skipped_entries(tmp_path, capsys):
    import json
    from stepwise.cli import main
    session = tmp_path / "session.jsonl"
    events = [ev_entry("gone-a1", 0, 2, "subtract", "3", "2026-11-02T08:59:00.000Z")] + _short_division("kept-a1")
    session.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    assert main(["import-session", str(session), "--store", str(tmp_path / "s.rl")]) == 0
    out = capsys.readouterr()
    assert "imported 1 attempts, 3 entries" in out.out
    assert "skipped 1 entries" in out.err and "gone-a1" in out.err


def test_reimport_replaces_error_types_after_a_classifier_change(mem, monkeypatch):
    shows = ("MATCH (:Entry {id: 'cls-a1:e2'})-[:SHOWS]->(t:ErrorType) RETURN t.id AS t ORDER BY t")
    events = _short_division("cls-a1", sub_value="2")
    import_events(mem, events)
    assert [r["t"] for r in mem.execute(shows)] == ["E_SUB_BASIC"]
    monkeypatch.setattr(get("long_division"), "classify", lambda step, value, ctx: "E_SUB_REGROUP")
    import_events(mem, events)
    assert [r["t"] for r in mem.execute(shows)] == ["E_SUB_REGROUP"]
