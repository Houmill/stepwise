"""Importer: judging entries, replacements, idempotence, timeline."""

import pytest


from stepwise.graph.importer import import_events, read_events, import_session_file
from stepwise.graph.store import counts, open_store, run_query
from stepwise.procedures import get

from stepwise.synth.generator import SYNTH_DIR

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


def test_non_ascii_digits_are_wrong_values_not_a_crash(tmp_path):
    """'²' passes str.isdigit but int() rejects it; '٣' is a digit only to Python. Both are just wrong."""
    from stepwise.procedures.base import as_int, norm
    assert as_int("²") is None and as_int("٣") is None and norm("²") == "²" and norm("٣.5") == "٣.5"
    events = read_events(SYNTH_DIR / "dev" / "dev-18.jsonl")
    n = 0
    for e in events:
        if e["type"] == "entry":
            e["value"] = "²" if n % 2 else "٣"
            n += 1
    with open_store(str(tmp_path / "s.rl")) as c:
        judged = import_events(c, events)
    assert all(e.correct_given_prior is not True for j in judged for e in j.entries)


def test_session_downloaded_mid_problem_then_again_gives_the_same_mastery(tmp_path):
    """The browser download always holds the whole session, so the same attempt arrives twice, the
    second time with more entries. The store must end where a single import of the full file ends."""
    events = read_events(SYNTH_DIR / "dev" / "dev-18.jsonl")
    starts = [i for i, e in enumerate(events) if e["type"] == "attempt_start"]
    current = "MATCH (m:Mastery {current: true})-[:OF]->(k:Skill) RETURN k.id AS skill, m.status AS status ORDER BY skill"
    differed = False
    for k in range(20, len(starts) - 1, 8):  # four cut points (all 25 passed when checked in full)
        full = events[:starts[k + 1]]
        part = events[:starts[k] + 3]  # the last attempt cut after its second entry
        with open_store(str(tmp_path / f"one{k}.rl")) as c:
            import_events(c, full)
            want = [r.data() for r in c.execute(current)]
        with open_store(str(tmp_path / f"two{k}.rl")) as c:
            import_events(c, part)
            before = [r.data() for r in c.execute(current)]
            import_events(c, full)
            got = [r.data() for r in c.execute(current)]
            again = counts(c)
            import_events(c, full)
            assert counts(c) == again  # an unchanged re-import still writes nothing
        assert got == want, k
        differed = differed or before != want
    assert differed  # at least one cut where the partial state really was different


def _one_attempt():
    events = read_events(SYNTH_DIR / "dev" / "dev-18.jsonl")
    end = next(i for i, e in enumerate(events) if e["type"] == "attempt_end")
    return events[:end + 1]


def test_times_are_stored_in_one_form(tmp_path):
    """Times are compared as strings, so '+01:00' or a missing fraction must not reach the store."""
    from stepwise.graph.importer import canon_time
    assert canon_time("2026-11-02T09:30:00+01:00", "x") == "2026-11-02T08:30:00.000Z"
    assert canon_time("2026-11-02T08:30:00.123456Z", "x") == "2026-11-02T08:30:00.123Z"
    assert canon_time("2026-11-02T08:30:00", "x") == "2026-11-02T08:30:00.000Z"
    plain = _one_attempt()
    shifted = [dict(e, at=e["at"].replace("Z", "+00:00")) for e in plain]
    stores = []
    for n, evs in enumerate((plain, shifted)):
        with open_store(str(tmp_path / f"{n}.rl")) as c:
            import_events(c, evs)
            stores.append([r.data() for r in c.execute(
                "MATCH (e:Entry) RETURN e.id AS id, e.at AS at ORDER BY id")])
    assert stores[0] == stores[1] and all(r["at"].endswith("Z") for r in stores[0])


def test_malformed_events_are_refused_with_a_message(tmp_path):
    import copy
    import pytest
    from stepwise.graph.importer import ImportError_
    good = _one_attempt()
    entry = next(i for i, e in enumerate(good) if e["type"] == "entry")

    def broken(change):
        evs = copy.deepcopy(good)
        change(evs)
        return evs

    cases = {
        "missing 'at'": lambda evs: evs[entry].pop("at"),
        "missing 'step_index'": lambda evs: evs[entry].pop("step_index"),
        "missing 'student'": lambda evs: evs[0].pop("student"),
        "not an ISO 8601 time": lambda evs: evs[entry].update(at="yesterday"),
        "unknown procedure": lambda evs: evs[0]["problem"].update(procedure="algebra"),
        "bad problem": lambda evs: evs[0]["problem"].update(operands=[1]),
        "not an earlier entry on step": lambda evs: evs[entry].update(replaces="someone-else:e0"),
    }
    for message, change in cases.items():
        with open_store(":memory:") as c:
            with pytest.raises(ImportError_, match=message):
                import_events(c, broken(change))


def test_a_repeated_entry_line_is_one_entry(mem):
    # two downloads joined: every line of the attempt twice; the wrong first entry must stay the first
    proc = get("long_division")
    evs = solve_events(proc, proc.problem((756, 4)), "dup-a1", "dup", wrong={2: "2"})
    (ja,) = import_events(mem, evs + [e for e in evs if e["type"] == "entry"])
    assert len(ja.entries) == len(proc.expected_steps(proc.problem((756, 4))))
    first = mem.execute("MATCH (e:Entry {id: 'dup-a1:e2'}) RETURN e.is_first AS f").fetchall()
    assert [r["f"] for r in first] == [True]


def test_an_entry_id_reused_in_another_attempt_is_refused(mem):
    from stepwise.graph.importer import ImportError_
    proc = get("long_division")
    a1 = solve_events(proc, proc.problem((756, 4)), "re-a1", "re")
    a2 = solve_events(proc, proc.problem((97, 4)), "re-a2", "re", minute=5)
    a2[1]["entry_id"] = a1[1]["entry_id"]
    with pytest.raises(ImportError_, match="two attempts"):
        import_events(mem, a1 + a2)
    import_events(mem, a1)                      # the same clash across two imports into one store
    with pytest.raises(ImportError_, match="already belongs to attempt re-a1"):
        import_events(mem, a2)


def test_import_commands_refuse_the_committed_stores(tmp_path):
    from stepwise.cli import STORES, main
    session = tmp_path / "s.jsonl"
    session.write_text("")
    for argv in (["import-session", str(session)], ["import-summary", str(tmp_path / "x.json")]):
        with pytest.raises(SystemExit, match="committed example store"):
            main(argv + ["--store", str(STORES / "class.rl")])


def test_bad_entries_are_refused_not_crashed(mem):
    from stepwise.graph.importer import ImportError_
    proc = get("long_division")
    evs = solve_events(proc, proc.problem((756, 4)), "bad-a1", "bad")
    clash = dict(evs[1], value="9")
    with pytest.raises(ImportError_, match="used twice"):
        import_events(mem, evs + [clash])
    evs[1]["ms_since_prev"] = "abc"
    with pytest.raises(ImportError_, match="ms_since_prev"):
        import_events(mem, evs)
