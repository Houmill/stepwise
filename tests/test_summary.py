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
