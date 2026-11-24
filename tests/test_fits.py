"""Per-entry check: which bug models reproduce a wrong entry exactly (procedures/fits.py)."""

import random

from stepwise.graph.importer import group_attempts, judge_attempt, misconceptions_for, read_events
from stepwise.graph.store import open_store
from stepwise.procedures import default_registry
from stepwise.procedures.fits import _EnumRng, fitting_bugs, possible_values

REG = default_registry()


def _fits(pid, operands, step_index, value, prior=None):
    proc = REG[pid]
    problem = proc.problem(operands)
    prior = dict(prior or {})
    if not prior:
        for s in proc.expected_steps(problem)[:step_index]:
            prior[s.index] = s.expected
    gp_steps = proc.expected_steps(problem, prior)
    return fitting_bugs(proc, problem, gp_steps[step_index], value, gp_steps[step_index].expected, prior)


def _step(pid, operands, kind, nth=0):
    return [s for s in REG[pid].expected_steps(REG[pid].problem(operands)) if s.kind == kind][nth]


def test_smaller_from_larger_is_recognised_and_a_random_value_is_not():
    s = _step("subtraction", (53, 17), "subtract_column")  # ones column: 13 - 7 = 6; smaller from larger: 7 - 3
    assert s.expected == "6"
    assert "smaller_from_larger" in _fits("subtraction", (53, 17), s.index, "4")
    assert _fits("subtraction", (53, 17), s.index, "0") == []


def test_fraction_patterns_on_the_written_value():
    s = _step("fraction_addsub", (1, 3, 1, 4, 0), "common_den")
    assert "add_denominators" in _fits("fraction_addsub", (1, 3, 1, 4, 0), s.index, "7")
    m = _step("fraction_multiply", (2, 3, 3, 4), "mul_den")
    assert "added_not_multiplied" in _fits("fraction_multiply", (2, 3, 3, 4), m.index, "7")


def test_every_option_of_a_choosing_bug_model_is_tried():
    def bug(problem, step, gp, prior, rng):
        a = rng.choice(["1", "2", "3"])
        return a + ("x" if rng.random() < 0.5 else "y")
    assert possible_values(bug, None, None, "0", {}) == {"1x", "1y", "2x", "2y", "3x", "3y"}
    r = _EnumRng([2])
    assert r.choice("abc") == "c" and r.sizes == [3]


def test_fits_do_not_depend_on_any_seed():
    s = _step("long_division", (756, 4), "estimate")
    a = _fits("long_division", (756, 4), s.index, "2")
    random.seed(1)
    assert _fits("long_division", (756, 4), s.index, "2") == a == ["quotient_one_high"]


def test_simulated_patterns_are_recovered_on_dev():
    from eval.fits import measure
    r = measure("dev")
    assert r["recall"] >= 0.99 and r["m_recall"] >= 0.99
    assert r["m_precision"] >= 0.9 and r["false_fit"] <= 0.05


def test_importer_writes_fits_and_the_class_store_keeps_them(store_copy):
    events = read_events("data/synth/dev/dev-18.jsonl")
    judged = [judge_attempt(raw) for raw in group_attempts(events)]
    fitted = [e for ja in judged for e in ja.entries if e.fits]
    assert fitted and all(e.correct_given_prior is False for e in fitted)
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        n = list(c.execute("MATCH (:Entry)-[f:FITS]->(:Misconception) RETURN count(f) AS n"))[0]["n"]
        expected = sum(len(misconceptions_for(ja.procedure, b)) for ja in judged for e in ja.entries for b in e.fits)
        assert n == expected > 0
    with open_store(store_copy("class.rl"), read_only=True) as c:
        n = list(c.execute("MATCH (:Entry)-[f:FITS]->(:Misconception) RETURN count(f) AS n"))[0]["n"]
        assert n > 0
