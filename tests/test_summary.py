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
