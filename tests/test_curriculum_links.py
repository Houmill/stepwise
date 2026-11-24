"""Published misconceptions, learning components and lessons (Learning Commons slice) and how they are linked."""

import json
import random
import shutil
from collections import Counter, defaultdict

import pytest

from stepwise.curriculum import skills as authored
from stepwise.curriculum.learning_commons import SLICE_PATH, load_extras
from stepwise.curriculum.misconceptions import MATCHES, UNMATCHED
from stepwise.graph.schema import load_vocabulary
from stepwise.graph.store import load_query, open_store, run_query
from stepwise.procedures import default_registry
from stepwise.procedures.base import Context

REG = default_registry()


def _bug_classifications(pid: str, n: int = 250):
    """bug model -> Counter of the error types the classifier gives its wrong values (prior entries all right)."""
    proc, rng, out = REG[pid], random.Random(f"links|{pid}"), defaultdict(Counter)
    for _ in range(n):
        problem = proc.generate_problem({}, seed=rng.randint(0, 10 ** 9))
        steps = proc.expected_steps(problem)
        prior = {}
        for step in steps:
            gp_steps = proc.expected_steps(problem, prior)
            gp = gp_steps[step.index].expected
            if gp is not None:
                for b in proc.bug_models_for(step.kind):
                    v = b.fn(problem, step, gp, prior, rng)
                    if v is not None and not proc.accepts(gp_steps[step.index], v, gp):
                        out[b.name][proc.classify(step, v, Context(problem, steps, dict(prior), gp))] += 1
            prior[step.index] = step.expected
    return out


def test_every_match_resolves_to_one_published_misconception():
    mis = load_extras()["misconception"]
    by_prefix = {m["prefix"]: m for m in mis}
    assert {m[3] for m in MATCHES} == set(by_prefix)
    for m in mis:
        assert m["author"] == "Eedi Ltd." and m["license"].endswith("/by/4.0/") and m["identifier"].startswith(m["prefix"])


def test_every_bug_model_is_matched_or_explained():
    matched = {(p, m[2]) for m in MATCHES for p in m[1]}
    for pid, proc in REG.items():
        names = {b.name for b in proc.bug_models}
        for p, bug in matched:
            if p == pid:
                assert bug in names, (pid, bug)
        for name in names:
            assert (pid, name) in matched or name in UNMATCHED, (pid, name)
    assert not {m[2] for m in MATCHES} & set(UNMATCHED)


@pytest.mark.parametrize("pid", sorted({p for m in MATCHES for p in m[1]}))
def test_matched_bug_models_are_classified_as_their_error_type(pid):
    got = _bug_classifications(pid)
    for et, procs, bug, _, _ in MATCHES:
        if pid not in procs:
            continue
        seen = got[bug]
        assert seen, (pid, bug, "never produced a wrong value")
        top, n = seen.most_common(1)[0]
        assert top == et and n >= 0.6 * sum(seen.values()), (pid, bug, et, dict(seen))


def test_lessons_and_components_belong_to_core_standards():
    ex = load_extras()
    core = {json.loads(l)["code"] for l in SLICE_PATH.read_text().splitlines()
            if json.loads(l)["type"] == "standard" and json.loads(l)["core"]}
    assert ex["lesson"] and ex["learningComponent"]
    assert {r["standard"] for r in ex["lesson"]} <= core
    assert {r["standard"] for r in ex["learningComponent"]} <= core
    assert all(r["author"] == "Illustrative Mathematics" for r in ex["lesson"])
    assert all(r["author"] == "Achievement Network" for r in ex["learningComponent"])
    assert set(authored.LESSON_HINTS) <= set(authored.SUBSKILLS)


def test_every_sub_skill_hint_finds_a_lesson():
    with open_store(":memory:") as c:
        load_vocabulary(c)
        for skill in authored.LESSON_HINTS:
            rows = run_query(c, "lessons_for", {"skill": skill, "limit": 3})
            assert rows and rows[0]["on_topic"], skill


def test_store_links_errors_to_misconceptions_and_explains_the_example(store_copy):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        n = list(c.execute("MATCH (:ErrorType)-[x:MATCHES]->(:Misconception) RETURN count(x) AS n"))[0]["n"]
        assert n == len({(m[0], m[3]) for m in MATCHES})
        alias = list(c.execute("MATCH (s:Student) RETURN s.alias AS a"))[0]["a"]
        rows = run_query(c, "known_misconceptions", {"alias": alias, "skill": "sub_regroup"})
        assert rows and all(r["source"] == "Eedi Ltd." for r in rows)
        assert all(m.split()[0] in ("E_SUB_REGROUP", "E_REGROUP_ZERO") for r in rows for m in r["matches"])
        assert rows[0]["fitting_entries"] >= 1 and len(rows[0]["fitting"]) == rows[0]["fitting_entries"]
        assert [r["fitting_entries"] for r in rows] == sorted((r["fitting_entries"] for r in rows), reverse=True)


def test_new_queries_are_read_only():
    for q in ("known_misconceptions", "lessons_for"):
        text = load_query(q).upper()
        assert not any(w in text for w in ("CREATE", "MERGE", "SET ", "DELETE", "REMOVE"))


def test_every_learning_component_has_an_authored_coverage():
    from stepwise.curriculum.coverage import COVERAGE
    lcs = load_extras()["learningComponent"]
    assert {r["identifier"][:8] for r in lcs} == set(COVERAGE)
    for level, proc, note in COVERAGE.values():
        assert level in ("checked", "partly", "not") and note
        assert (proc is None) == (level == "not") and (proc is None or proc in REG)
    with open_store(":memory:") as c:
        load_vocabulary(c)
        n = list(c.execute("MATCH (:Procedure)-[x:PRACTISES]->(:LearningComponent) RETURN count(x) AS n"))[0]["n"]
        assert n == sum(1 for v in COVERAGE.values() if v[1])
