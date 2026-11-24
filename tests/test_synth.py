"""Synthetic students: determinism, archetypes, and truth never entering a store."""

import json
from dataclasses import fields

from stepwise.graph.importer import import_session_file
from stepwise.graph.store import open_store
from stepwise.synth.generator import Truth, generate_split, load_truths

TRUTH_FIELDS = {f.name for f in fields(Truth)} - {"alias"}
ARCHETYPES = {"single_gap", "two_gaps", "late_gap", "careless", "clean", "slow", "thin"}


def _gen(tmp_path, name, seed):
    s, t = tmp_path / name / "synth", tmp_path / name / "truth"
    generate_split("dev", n=6, seed=seed, synth_dir=s, truth_dir=t)
    return s / "dev", t / "dev"


def test_same_seed_same_bytes(tmp_path):
    a_s, a_t = _gen(tmp_path, "a", 77)
    b_s, b_t = _gen(tmp_path, "b", 77)
    for f in sorted(a_s.iterdir()):
        assert f.read_bytes() == (b_s / f.name).read_bytes()
    for f in sorted(a_t.iterdir()):
        assert f.read_bytes() == (b_t / f.name).read_bytes()
    c_s, _ = _gen(tmp_path, "c", 78)
    assert any(f.read_bytes() != (c_s / f.name).read_bytes() for f in a_s.iterdir())


def test_events_hold_no_truth(tmp_path):
    s, t = _gen(tmp_path, "a", 5)
    for f in s.iterdir():
        for line in f.read_text().splitlines():
            ev = json.loads(line)
            assert not (TRUTH_FIELDS & set(ev)), ev
            assert not any(str(v) in ARCHETYPES for v in ev.values())


def _assert_no_truth(conn):
    for r in conn.execute("MATCH (n) RETURN labels(n) AS l, properties(n) AS p"):
        assert not (TRUTH_FIELDS & set(r["p"])), (r["l"], r["p"])
        for v in r["p"].values():
            assert not (isinstance(v, str) and v in ARCHETYPES), (r["l"], r["p"])


def test_truth_never_appears_in_an_imported_store(tmp_path):
    s, t = _gen(tmp_path, "a", 9)
    path = str(tmp_path / "st.rl")
    with open_store(path) as c:
        for f in sorted(s.iterdir()):
            import_session_file(c, f)
        _assert_no_truth(c)


def test_truth_never_appears_in_committed_stores(store_copy):
    for name in ("student_single_gap.rl", "student_thin_data.rl", "class.rl"):
        with open_store(store_copy(name), read_only=True) as c:
            _assert_no_truth(c)


def test_dev_split_has_every_archetype():
    truths = load_truths("dev")
    assert len(truths) == 30
    assert {t.archetype for t in truths} == ARCHETYPES
    for t in truths:
        assert all(t.levels[g] == "gap" for g in t.gaps)
