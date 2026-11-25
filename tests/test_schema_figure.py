"""E2: the README's graph-model figure is drawn from schema.RELATIONSHIPS, which must match what the stores hold."""

import importlib.util

from conftest import ROOT

from stepwise.agent.policies import GraphRulesPolicy, HypothesisRulesPolicy
from stepwise.agent.session import run_session
from stepwise.graph.schema import CONSTRAINTS, LAYERS, RELATIONSHIPS
from stepwise.graph.store import open_store, rows
from stepwise.synth.generator import load_truths

TRIPLES = "MATCH (a)-[r]->(b) RETURN DISTINCT labels(a)[0] AS a, type(r) AS t, labels(b)[0] AS b"


def triples(conn):
    return {(x["a"], x["t"], x["b"]) for x in rows(conn, TRIPLES)}


def test_relationships_are_exactly_what_the_stores_and_a_policy_run_write(store_copy):
    seen = set()
    for name in ("student_single_gap.rl", "student_thin_data.rl", "class.rl"):
        with open_store(store_copy(name), read_only=True) as c:
            seen |= triples(c)
    truth = next(t for t in load_truths("dev") if t.alias == "dev-18")
    with open_store(":memory:") as c:
        run_session(c, truth, GraphRulesPolicy(), budget=2)
        seen |= triples(c)
    with open_store(":memory:") as c:
        run_session(c, truth, HypothesisRulesPolicy(), budget=3)   # the hypothesis loop (Experiment 5a)
        seen |= triples(c)
    assert seen == set(RELATIONSHIPS)


def test_every_label_is_drawn_once_and_has_a_constraint():
    drawn = [l for labels in LAYERS.values() for l in labels]
    assert sorted(drawn) == sorted({l for _, l, _ in CONSTRAINTS}) == sorted(set(drawn))
    assert {a for a, _, _ in RELATIONSHIPS} | {b for _, _, b in RELATIONSHIPS} == set(drawn)


def test_committed_figure_source_is_current_and_in_the_readme():
    spec = importlib.util.spec_from_file_location("schema_figure", ROOT / "scripts" / "schema_figure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (ROOT / "docs" / "media" / "schema.dot").read_text(encoding="utf-8") == mod.dot_source()
    svg = (ROOT / "docs" / "media" / "schema.svg").read_text(encoding="utf-8")
    for _, t, _ in RELATIONSHIPS:
        assert f">{t}<" in svg, t
    assert "](docs/media/schema.svg)" in (ROOT / "README.md").read_text(encoding="utf-8")
