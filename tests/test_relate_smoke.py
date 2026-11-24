"""M0 smoke test: a Relate store round-trips through close and a read-only reopen."""

import relate
import pytest

from stepwise.graph.store import open_store


def test_store_roundtrip_read_only(tmp_path):
    path = str(tmp_path / "smoke.rl")
    with open_store(path) as c:
        c.execute("CREATE (:Skill {id: 'a'})-[:REQUIRES]->(:Skill {id: 'b'})")
    with open_store(path, read_only=True) as c:
        rows = c.execute("MATCH (a:Skill)-[:REQUIRES]->(b:Skill) RETURN a.id AS a, b.id AS b").fetchall()
        assert [(r["a"], r["b"]) for r in rows] == [("a", "b")]
        with pytest.raises(relate.Error):
            c.execute("CREATE (:Skill {id: 'c'})")


def test_one_handle_per_store(tmp_path):
    path = str(tmp_path / "lock.rl")
    with open_store(path) as c:
        c.execute("CREATE (:X)")
        with pytest.raises(relate.OperationalError):
            relate.connect(path, read_only=True)
