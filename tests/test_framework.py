"""A procedure defined only here runs end to end with no framework changes:
generator, steps with follow-through, classifier, importer, mastery, root cause,
validator and the simulated student all work from the module alone."""

import random
from typing import Dict, Optional

from stepwise.agent.validator import Decision, validate
from stepwise.diagnosis import diagnose
from stepwise.graph.importer import import_events
from stepwise.procedures import default_registry
from stepwise.procedures.base import (E_UNCLASSIFIED, ErrorTypeDef, FeatureSpec, Procedure, Step, as_int)
from stepwise.synth.generator import START, SimStudent, Truth

from conftest import solve_events


class AddThenDouble(Procedure):
    """Toy procedure: write a + b, then double what you wrote."""

    id = "add_then_double"
    name = "Add, then double"
    whole_skill = "fake_whole"
    step_kinds = ("add", "double")
    skills_used = ("fake_add", "fake_double")
    error_types = (
        ErrorTypeDef("E_FAKE_ADD", "Sum wrong", "The sum is wrong.", ("fake_add",)),
        ErrorTypeDef("E_FAKE_DOUBLE", "Double wrong", "The doubling is wrong.", ("fake_double",)),
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "No rule matched.", ()),
    )
    features = (FeatureSpec("big", (True, False), description="sum at least 10"),)

    def describe(self, operands):
        return {"big": operands[0] + operands[1] >= 10}

    def random_operands(self, rng, constraints):
        return (rng.randint(1, 9), rng.randint(1, 9))

    def valid_operands(self, operands):
        return len(operands) == 2 and all(1 <= o <= 9 for o in operands)

    def expected_steps(self, problem, prior_entries: Optional[Dict[int, str]] = None):
        a, b = problem.operands
        double = str(2 * (a + b))
        if prior_entries is not None:
            s = as_int(prior_entries.get(0))
            double = str(2 * s) if s is not None else None
        return [Step(0, "add", "fake_add", str(a + b)), Step(1, "double", "fake_double", double)]

    def classify(self, step, value, context):
        return "E_FAKE_ADD" if step.kind == "add" else "E_FAKE_DOUBLE"

    def final_correct(self, problem, final_values):
        return final_values.get(1) == str(2 * sum(problem.operands))

    def layout(self, problem):
        return {"rows": 1, "cols": 2, "cells": [{"r": 0, "c": i, "step": i, "w": 1} for i in range(2)], "lines": []}


def registry():
    reg = default_registry()
    reg["add_then_double"] = AddThenDouble()
    return reg


def test_fake_procedure_end_to_end(mem):
    reg = registry()
    proc = reg["add_then_double"]
    events = []
    for i in range(7):
        p = proc.generate_problem({"big": True}, seed=i)
        a, b = p.operands
        # the sum is always one too high; the doubling is right given that sum
        wrong = {0: str(a + b + 1), 1: str(2 * (a + b + 1))}
        events += solve_events(proc, p, f"fake-a{i}", "fake-01", day=3, minute=i, wrong=wrong)
    judged = import_events(mem, events, reg)
    assert all(not j.final_correct for j in judged)
    assert all(j.entries[1].correct_given_prior and not j.entries[1].correct_abs for j in judged)
    d = diagnose(mem, "fake-01")
    assert d.top == ["fake_add"]
    assert set(d.struggling) == {"fake_add", "fake_whole"}
    assert d.causes[0].evidence and d.causes[0].evidence[0]["error"] == "E_FAKE_ADD"
    status = {r["k"]: r["s"] for r in mem.execute(
        "MATCH (:Student {alias: 'fake-01'})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k:Skill) "
        "RETURN k.id AS k, m.status AS s")}
    assert status["fake_double"] == "mastered"  # follow-through is not an error


def test_fake_procedure_in_validator_and_simulator(mem):
    reg = registry()
    import_events(mem, [], reg)  # loads the vocabulary including the fake skills
    ok = validate(mem, "x", Decision("add_then_double", {"big": False}, "fake_add", ""), registry=reg)
    assert ok.accepted and not ok.problem.feature_dict()["big"]
    bad = validate(mem, "x", Decision("add_then_double", {"big": "yes"}, None, ""), registry=reg)
    assert not bad.accepted
    truth = Truth("sim", "dev", 1, "single_gap", ["fake_add"], {"fake_add": "gap", "fake_double": "strong"},
                  {"fake_add": 0.35, "fake_double": 0.97}, 0.0, 1.0, 1)
    events, _, _ = SimStudent(truth, reg).attempt(ok.problem, "sim-a1", START, random.Random(0))
    assert [e["type"] for e in events][0] == "attempt_start" and len(events) >= 4
