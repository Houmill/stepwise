"""Student summary export and teacher-store import."""

from stepwise.graph.store import counts, open_store
from conftest import alias_of
from stepwise.report.summary import SCHEMA, export_summary, import_summary, read_summary, write_summary


def test_summary_carries_only_evidence(store_copy, tmp_path):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        alias = alias_of(c)
        s = export_summary(c, alias, "student_single_gap.rl")
        all_entries = c.execute("MATCH (e:Entry) RETURN count(e) AS n").single()["n"]
    assert s["schema"] == SCHEMA and s["student"] == alias
    ids = {e["id"] for e in s["entries"]}
    assert ids == {i for m in s["mastery"] for i in m["based_on"]}
    assert 0 < len(ids) < all_entries
    # Only current judgements cite entries; a superseded version keeps how many it was based on.
    old = [m for m in s["mastery"] if not m["current"]]
    assert old and all(m["based_on"] == [] and m["evidence_count"] > 0 for m in old)
    assert all(m["based_on"] and m["evidence_count"] == len(m["based_on"]) for m in s["mastery"] if m["current"])
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        cited_now = c.execute("MATCH (:Mastery {current: true})-[:BASED_ON]->(e:Entry) "
                              "RETURN count(DISTINCT e) AS n").single()["n"]
        firsts = c.execute("MATCH (e:Entry {is_first: true}) RETURN count(e) AS n").single()["n"]
    assert len(ids) == cited_now and len(ids) < firsts / 2  # not the student's whole practice (rule 10)
    for skill in {m["skill"] for m in s["mastery"]}:  # versions listed in order
        seqs = [m["seq"] for m in s["mastery"] if m["skill"] == skill]
        assert seqs == list(range(1, len(seqs) + 1))
    assert all(e["step_kind"] and e["step_skill"] for e in s["entries"])
    assert {"ms_since_prev", "idle_flag"}.isdisjoint(s["entries"][0])
    path = tmp_path / "s.json"
    write_summary(s, path)
    assert read_summary(path) == s


def test_import_twice_gives_identical_counts(store_copy, tmp_path):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        s = export_summary(c, alias_of(c))
    with open_store(str(tmp_path / "class.rl")) as t:
        import_summary(t, s)
        once = counts(t)
        import_summary(t, s)
        twice = counts(t)
    assert once == twice
    assert once["Student"] == 1 and once["Mastery"] == len(s["mastery"])
    assert once["[:SUPERSEDES]"] == sum(1 for m in s["mastery"] if m["supersedes"])
    assert "Attempt" not in once and "Step" not in once  # raw step data stays in the student store


def test_another_student_under_the_same_alias_is_refused(tmp_path):
    """Two students who typed the same pseudonym must not be merged into one record."""
    import pytest
    from stepwise.graph.importer import import_events, read_events
    from stepwise.report.summary import SummaryConflict
    from stepwise.synth.generator import SYNTH_DIR
    summaries = []
    for src in ("dev-18", "dev-03"):
        text = (SYNTH_DIR / "dev" / f"{src}.jsonl").read_text(encoding="utf-8").replace(src, "same-01")
        path = tmp_path / f"{src}.jsonl"
        path.write_text(text, encoding="utf-8")
        with open_store(":memory:") as c:
            import_events(c, read_events(path))
            summaries.append(export_summary(c, "same-01"))
    with open_store(str(tmp_path / "class.rl")) as t:
        import_summary(t, summaries[0])
        once = counts(t)
        with pytest.raises(SummaryConflict):
            import_summary(t, summaries[1])
        assert counts(t) == once  # nothing of the second student was written
        import_summary(t, summaries[0])  # the same student again is still fine
        assert counts(t) == once


def test_summary_and_class_store_say_where_the_data_came_from(store_copy, tmp_path):
    from stepwise.diagnosis import data_modes, source_sentence
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        alias = alias_of(c)
        assert data_modes(c, alias) == ["synthetic"]
        s = export_summary(c, alias)
    assert {e["mode"] for e in s["entries"]} == {"synthetic"}
    with open_store(str(tmp_path / "class.rl")) as t:
        import_summary(t, s)
        assert data_modes(t) == ["synthetic"]
    with open_store(store_copy("class.rl"), read_only=True) as c:
        assert data_modes(c) == ["synthetic"]  # the committed class store
    assert "synthetic" in source_sentence(["synthetic"])
    assert "synthetic" not in source_sentence(["captured"])
    assert "does not record" in source_sentence(["unknown"])


def _divisions(aid, n, day):
    from conftest import solve_events
    from stepwise.procedures import get
    proc = get("long_division")
    out = []
    for i in range(n):
        out += solve_events(proc, proc.problem((53, 7)), f"{aid}{i}", "w", day=day, minute=i, wrong={2: "16"})
    return out


def test_a_newer_summary_drops_the_entries_of_superseded_versions(tmp_path):
    """Importing the same student again later: the class store keeps only what the current judgements cite."""
    from stepwise.graph.importer import import_events
    with open_store(":memory:") as c:
        import_events(c, _divisions("w-a", 6, day=2))
        early = export_summary(c, "w")
        import_events(c, _divisions("w-b", 14, day=4))  # more than a window: the first problems drop out
        late = export_summary(c, "w")
    with open_store(str(tmp_path / "class.rl")) as t:
        import_summary(t, early)
        import_summary(t, late)
        held = {r["id"] for r in t.execute("MATCH (e:Entry) RETURN e.id AS id")}
        citing = {r["c"] for r in t.execute("MATCH (m:Mastery)-[:BASED_ON]->(:Entry) RETURN DISTINCT m.current AS c")}
        once = counts(t)
        import_summary(t, late)
        assert counts(t) == once
    assert held == {e["id"] for e in late["entries"]}
    assert not any(i.startswith("w-a") for i in held)  # the early problems are out of every current window
    assert any(i.startswith("w-a") for i in {e["id"] for e in early["entries"]})
    assert citing == {True}


def test_summary_rules_version_is_that_of_the_current_judgements():
    from stepwise.graph.importer import import_events
    from stepwise.rules.mastery import load_config
    rv = load_config()["rules_version"]
    with open_store(":memory:") as c:
        import_events(c, _divisions("w-a", 6, day=2) + _divisions("w-b", 6, day=4))
        assert export_summary(c, "w")["rules_version"] == rv
        c.execute("MATCH (m:Mastery {current: false}) SET m.rules_version = 'r0'")  # older history
        assert export_summary(c, "w")["rules_version"] == rv
        c.execute("MATCH (m:Mastery {current: true})-[:OF]->(:Skill {id: 'long_division'}) "
                  "SET m.rules_version = 'r1'")  # one judgement not renewed since an older rules version
        assert export_summary(c, "w")["rules_version"] == ",".join(sorted({"r1", rv}))


def test_an_older_summary_after_a_newer_one_is_refused(tmp_path):
    import pytest
    from stepwise.graph.importer import import_events, read_events
    from stepwise.report.summary import SummaryConflict
    from stepwise.synth.generator import SYNTH_DIR
    evs = read_events(SYNTH_DIR / "dev" / "dev-11.jsonl")
    cut = [i for i, e in enumerate(evs) if e["type"] == "attempt_start"][20]
    older, newer = [], []
    for part, out in ((evs[:cut], older), (evs, newer)):
        with open_store(":memory:") as c:
            import_events(c, [dict(e) for e in part])
            out.append(export_summary(c, "dev-11"))
    with open_store(str(tmp_path / "class.rl")) as t:
        import_summary(t, older[0])  # older first, then newer: the normal order
        import_summary(t, newer[0])
        with pytest.raises(SummaryConflict, match="older"):
            import_summary(t, older[0])
        current = t.execute("MATCH (m:Mastery {current: true})-[:OF]->(k:Skill) "
                            "RETURN k.id AS k, count(m) AS n").fetchall()
    assert current and all(r["n"] == 1 for r in current)

def test_a_student_store_or_a_malformed_summary_is_refused(store_copy):
    import pytest
    path = store_copy("student_single_gap.rl")
    with open_store(path) as c:
        s = export_summary(c, alias_of(c))
        before = counts(c)
        with pytest.raises(ValueError, match="student store"):
            import_summary(c, s)
        assert counts(c) == before
        bad = dict(s, mastery=[dict(s["mastery"][0], opportunities="<img src=x onerror=alert(1)>")])
        with pytest.raises(ValueError, match="does not match"):
            import_summary(c, bad)
        with pytest.raises(ValueError, match="does not match"):
            import_summary(c, dict(s, mastery=[dict(s["mastery"][0], status="brilliant")]))
        half = {k: v for k, v in s["mastery"][0].items() if k != "alltime_opportunities"}  # r6 fields: both or neither
        with pytest.raises(ValueError, match="does not match"):
            import_summary(c, dict(s, mastery=[dict(half, alltime_accuracy=0.3)]))
